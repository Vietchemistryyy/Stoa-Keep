"""Route của chi tiêu nhóm, gắn vào router của module nên dùng chung cách đổi lỗi thành 404, 403.

Form ghi, sửa và tấm trả tiền là trang riêng khi mở bằng đường dẫn thường. HTMX mở thì chỉ trả phần
tờ giấy, để group-bills.js đặt vào hộp thoại ngay trên cuộc trò chuyện.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.bank_accounts import (
    BankAccountInput,
    InvalidBankAccountError,
    get_bank_account,
    get_bank_account_input,
    make_account_qr,
    save_bank_account,
)
from stoa_keep.core.banks import BANKS
from stoa_keep.core.money import Money, MoneyError, format_amount, sum_money
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date
from stoa_keep.modules.groups import debts, expense_service, receipts, reminders, service
from stoa_keep.modules.groups.bills import Bill, SplitMethod
from stoa_keep.modules.groups.models import GroupExpense
from stoa_keep.modules.groups.pushes import (
    corrected_payment_push,
    expense_pushes,
    reminder_pushes,
)
from stoa_keep.modules.groups.templating import templates
from stoa_keep.modules.groups.transfers import get_transfer_details

router = APIRouter()


class BillFields(BaseModel):
    """Các ô của form hóa đơn. `part_owners` và `parts` đi theo cặp: mỗi người một ô tiền."""

    amount: str = ""
    description: str = ""
    spent_on: str = ""
    split_method: SplitMethod = "even"
    participants: list[int] = []
    part_owners: list[int] = []
    parts: list[str] = []


@dataclass(frozen=True)
class BillForm:
    """Những gì người dùng đã nhập, để hiện lại khi có ô chưa hợp lệ."""

    amount: str
    description: str
    spent_on: str
    split_method: SplitMethod
    participant_ids: list[int]  # người phải trả phần của mình
    part_by_person: dict[int, str]  # chữ trong ô tiền của từng người
    errors: dict[str, str] = field(default_factory=dict)


class PartError(ValueError):
    """Số trả một phần không dùng được, kèm câu hiện dưới ô nhập."""


@dataclass(frozen=True)
class BillPerson:
    """Một dòng trong form. Người đã rời nhóm vẫn có mặt khi sửa hóa đơn cũ có họ."""

    user_id: int
    name: str
    avatar_version: str | None


def debt_context(
    session: Session, user: User, group_id: int, all_debts: list[debts.Debt] | None = None
) -> dict[str, object]:
    """Biến mà `_expense_strip.html` cần: mình nợ ai, ai nợ mình, hóa đơn nào còn ghim."""
    all_debts = all_debts or debts.list_debts(session, user.id, group_id)
    to_pay = [debt for debt in all_debts if debt.to_pay.amount_minor > 0]
    to_receive = [debt for debt in all_debts if debt.to_pay.amount_minor < 0]
    return {
        "group_id": group_id,
        "debts_to_pay": to_pay,
        "debts_to_receive": to_receive,
        "even_debts": [debt for debt in all_debts if debt.to_pay.amount_minor == 0],
        "total_to_pay": sum_money([debt.to_pay for debt in to_pay], "VND"),
        "pinned_bills": expense_service.list_pinned_bills(session, user.id, group_id),
        "total_to_receive": sum_money([-debt.to_pay for debt in to_receive], "VND"),
    }


def _overview_context(session: Session, user: User, group_id: int) -> dict[str, object]:
    """Biến của `_group_debts.html`: ai nợ ai, và tài khoản nhận tiền của mình."""
    all_debts = debts.list_debts(session, user.id, group_id)
    return {
        **debt_context(session, user, group_id, all_debts),
        "viewer_id": user.id,
        "reminder_ids": reminders.list_reminders(session, group_id, all_debts),
        "can_remind": reminders.can_remind(session, user.id, group_id),
        "own_account": get_bank_account(session, user.id),
        "group_debts": debts.list_group_debts(session, user.id, group_id),
        "unconfirmed_receipts": receipts.list_unconfirmed_receipts(session, user.id, group_id),
    }


def _is_in_place(request: Request) -> bool:
    """HTMX đang hỏi phần tờ giấy để đặt vào hộp thoại, không phải mở cả trang."""
    return "HX-Request" in request.headers


def _finish(request: Request, group_id: int) -> Response:
    """Xong việc: hộp thoại đóng và khung chat lấy ngay tin mới; trang thường thì về danh sách."""
    if _is_in_place(request):
        return Response(status_code=204, headers={"HX-Trigger": "expense-recorded"})
    return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)


def _finish_without_message(request: Request, group_id: int) -> Response:
    """Như `_finish`, cho việc không tạo tin nào trong nhóm: phải tự bảo cột tổng lấy lại."""
    response = _finish(request, group_id)
    if _is_in_place(request):
        response.headers["HX-Trigger"] = "expense-recorded, expenses-changed"
    return response


def _slip_response(
    request: Request, template: str, context: dict[str, object], *, has_problem: bool
) -> HTMLResponse:
    """Tờ giấy trong hộp thoại, hoặc cả trang có tờ giấy đó. Cùng địa chỉ nên phải có `Vary`."""
    return templates.TemplateResponse(
        request,
        template,
        {**context, "is_in_place": _is_in_place(request)},
        status_code=400 if has_problem else 200,
        headers={"Vary": "HX-Request"},
    )


# ---------- Form hóa đơn ----------


def _blank_form(user: User, members: list[service.GroupMember]) -> BillForm:
    """Mặc định là khoản mình trả hôm nay, chia đều cho cả nhóm."""
    return BillForm(
        amount="",
        description="",
        spent_on=format_date(logical_today_for(user)),
        split_method="even",
        participant_ids=[member.user_id for member in members],
        part_by_person={},
    )


def _form_from_bill(bill: Bill) -> BillForm:
    return BillForm(
        amount=format_amount(bill.amount),
        description=bill.description,
        spent_on=format_date(bill.spent_on),
        split_method=bill.split_method,
        participant_ids=[share.user_id for share in bill.shares],
        part_by_person={}
        if bill.split_method == "even"
        else {share.user_id: format_amount(share.item) for share in bill.shares},
    )


def _form_from_fields(fields: BillFields) -> BillForm:
    return BillForm(
        amount=fields.amount,
        description=fields.description,
        spent_on=fields.spent_on,
        split_method=fields.split_method,
        participant_ids=fields.participants,
        # Hai danh sách dài khác nhau thì phần thừa bỏ đi: trang của mình luôn gửi đủ cặp
        part_by_person=dict(zip(fields.part_owners, fields.parts, strict=False)),
    )


def _read_parts(form: BillForm) -> dict[int, Money]:
    """Tiền của từng người được chọn; ô trống hay số 0 là người đó không tham gia.

    Người bị bỏ chọn thì chữ trong ô vẫn được giữ lại trong form nhưng không tính."""
    parts = {}
    for user_id, text in form.part_by_person.items():
        if user_id not in form.participant_ids or text.strip() in ("", "0"):
            continue
        try:
            parts[user_id] = Money.parse(text, "VND")
        except MoneyError:
            form.errors["participants"] = (
                f"Chưa hiểu số tiền {text[:20]}. Viết như 58k, 58.000 hoặc 1tr2"
            )
    return parts


def _draft_from_form(form: BillForm) -> expense_service.SharedExpenseDraft | None:
    """Đổi chữ trong form thành số tiền và ngày; ô nào sai thì ghi vào `form.errors`."""
    amount: Money | None = None
    spent_on: date | None = None
    parts = {} if form.split_method == "even" else _read_parts(form)
    try:
        # Không giảm giá thì khỏi gõ tổng: để trống là cộng các phần lại
        amount = (
            sum_money(parts.values(), "VND")
            if parts and not form.amount.strip()
            else Money.parse(form.amount, "VND")
        )
    except MoneyError:
        form.errors["amount"] = "Viết số tiền như 50.000, 50k hoặc 1tr2"
    try:
        spent_on = parse_date(form.spent_on) if form.spent_on else None
    except ValueError:
        form.errors["spent_on"] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026"
    if amount is None or form.errors:
        return None
    return expense_service.SharedExpenseDraft(
        amount=amount,
        description=form.description,
        participant_ids=frozenset(form.participant_ids if form.split_method == "even" else parts),
        spent_on=spent_on,
        split_method=form.split_method,
        parts=parts,
    )


def _bill_form_response(
    request: Request, session: Session, user: User, group_id: int, form: BillForm, bill: Bill | None
) -> HTMLResponse:
    """`bill` là hóa đơn đang sửa, None là ghi mới."""
    people = [
        BillPerson(member.user_id, member.name, member.avatar_version)
        for member in service.list_members(session, user.id, group_id)
    ]
    if bill:
        known_ids = {person.user_id for person in people}
        former = {bill.payer_id: bill.payer_name} | {
            share.user_id: share.name for share in bill.shares
        }
        people += [
            BillPerson(user_id, name, None)
            for user_id, name in former.items()
            if user_id not in known_ids
        ]
    return _slip_response(
        request,
        "groups/bill_form.html",
        {
            "group_id": group_id,
            "group_name": service.get_group(session, user.id, group_id).name,
            "viewer_id": user.id,
            "people": people,
            "form": form,
            "bill": bill,
            "today": logical_today_for(user),
        },
        has_problem=bool(form.errors),
    )


def _save_from_form(
    session: Session, user: User, group_id: int, form: BillForm, bill: Bill | None
) -> GroupExpense | None:
    """Ghi mới hoặc sửa. Chưa hợp lệ thì trả về None, lý do nằm trong `form.errors`."""
    draft = _draft_from_form(form)
    if draft is None:
        return None
    try:
        if bill:
            return expense_service.edit_expense(session, user, group_id, bill.id, draft)
        return expense_service.record_expense(session, user, group_id, draft)
    except expense_service.ExpenseNotRecordedError as error:
        form.errors[error.field] = str(error)
        return None


def _send_expense_pushes(
    background: BackgroundTasks, session: Session, user: User, expense: GroupExpense
) -> None:
    for push in expense_pushes(session, user, expense):
        background.add_task(send_push, *push)


@router.get("/{group_id}/expenses/new", response_class=HTMLResponse)
def new_bill_page(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    form = _blank_form(user, service.list_members(session, user.id, group_id))
    return _bill_form_response(request, session, user, group_id, form, None)


@router.post("/{group_id}/expenses")
def record_expense(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    fields: Annotated[BillFields, Form()],
) -> Response:
    service.get_group(session, user.id, group_id)  # người ngoài nhận 404 trước khi xét form
    form = _form_from_fields(fields)
    expense = _save_from_form(session, user, group_id, form, None)
    if expense is None:
        return _bill_form_response(request, session, user, group_id, form, None)
    _send_expense_pushes(background, session, user, expense)
    return _finish(request, group_id)


@router.get("/{group_id}/expenses/{group_expense_id}", response_class=HTMLResponse)
def bill_page(
    request: Request,
    group_id: int,
    group_expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
) -> HTMLResponse:
    """Cả hóa đơn, hoặc lần trả nợ kèm chỗ xác nhận đã nhận tiền và nút hoàn tác."""
    return _bill_response(request, session, user, group_id, group_expense_id)


def _bill_response(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    group_expense_id: int,
    typed_amount: str = "",
    receipt_error: str | None = None,
) -> HTMLResponse:
    return _slip_response(
        request,
        "groups/bill.html",
        {
            "bill": expense_service.get_bill(session, user.id, group_id, group_expense_id),
            "group_id": group_id,
            "group_name": service.get_group(session, user.id, group_id).name,
            "typed_amount": typed_amount,
            "receipt_error": receipt_error,
        },
        has_problem=receipt_error is not None,
    )


@router.get("/{group_id}/expenses/{group_expense_id}/edit", response_class=HTMLResponse)
def edit_bill_page(
    request: Request,
    group_id: int,
    group_expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
) -> HTMLResponse:
    bill = expense_service.get_changeable_bill(session, user.id, group_id, group_expense_id)
    return _bill_form_response(request, session, user, group_id, _form_from_bill(bill), bill)


@router.post("/{group_id}/expenses/{group_expense_id}/edit")
def edit_expense(
    request: Request,
    group_id: int,
    group_expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    fields: Annotated[BillFields, Form()],
) -> Response:
    bill = expense_service.get_changeable_bill(session, user.id, group_id, group_expense_id)
    form = _form_from_fields(fields)
    if _save_from_form(session, user, group_id, form, bill) is None:
        return _bill_form_response(request, session, user, group_id, form, bill)
    return _finish(request, group_id)


@router.post("/{group_id}/expenses/{group_expense_id}/delete")
def delete_expense(
    request: Request,
    group_id: int,
    group_expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    expense_service.delete_expense(session, user.id, group_id, group_expense_id)
    return _finish(request, group_id)


# ---------- Trả tiền ----------


def _read_part(text: str, debt: debts.Debt) -> Money | None:
    """Số trả một phần mà người dùng gõ. Để trống hoặc gõ đúng số còn nợ là trả hết."""
    if not text.strip():
        return None
    try:
        part = Money.parse(text, "VND")
    except MoneyError:
        raise PartError("Viết số tiền như 50.000, 50k hoặc 1tr2") from None
    owed = max(debt.to_pay, -debt.to_pay)
    if part > owed:
        raise PartError(f"Chỉ còn nợ {owed}")
    return None if part == owed else part


def _debt_response(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    person_id: int,
    error: str | None = None,
    part_text: str = "",
) -> HTMLResponse:
    all_debts = debts.list_debts(session, user.id, group_id)
    # None là hai bên không còn gì
    debt = next((debt for debt in all_debts if debt.user_id == person_id), None)
    part, part_error = None, ""
    try:
        part = _read_part(part_text, debt) if debt else None
    except PartError as problem:
        part_error = str(problem)
    return_url = str(request.url_for("debt_page", group_id=group_id, user_id=person_id))
    return _slip_response(
        request,
        "groups/debt.html",
        {
            "group_id": group_id,
            "group_name": service.get_group(session, user.id, group_id).name,
            "viewer_id": user.id,
            "debt": debt,
            "transfer_details": get_transfer_details(session, user, debt, return_url, amount=part),
            "needs_bank_account": get_bank_account(session, user.id) is None,
            "settlement_error": error,
            "part": part,
            "part_text": part_text,
            "part_error": part_error,
        },
        has_problem=bool(error or part_error),
    )


@router.get("/{group_id}/debts/{user_id}", response_class=HTMLResponse)
def debt_page(
    request: Request,
    group_id: int,
    user_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    part: str = "",
) -> HTMLResponse:
    """Mình và người này nợ nhau những gì, và nút ghi là đã trả. `part` là số trả một phần."""
    return _debt_response(request, session, user, group_id, user_id, part_text=part)


@router.post("/{group_id}/settlements")
def settle(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    payer: Annotated[int, Form()] = 0,
    receiver: Annotated[int, Form()] = 0,
    amount_minor: Annotated[int, Form()] = 0,
    part_minor: Annotated[int | None, Form()] = None,
    offsets_debts: Annotated[bool, Form()] = True,
) -> Response:
    try:
        settlement = debts.settle(
            session,
            user,
            group_id,
            payer,
            receiver,
            Money(amount_minor, "VND"),
            part=None if part_minor is None else Money(part_minor, "VND"),
            offsets_debts=offsets_debts,
        )
    except debts.SettlementOutdatedError as error:
        person_id = receiver if user.id == payer else payer
        return _debt_response(request, session, user, group_id, person_id, str(error))
    if settlement:
        _send_expense_pushes(background, session, user, settlement)
    return _finish(request, group_id)


@router.post("/{group_id}/expenses/{group_expense_id}/receipt")
def confirm_receipt(
    request: Request,
    group_id: int,
    group_expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    is_full: Annotated[bool, Form()] = False,
    amount: Annotated[str, Form()] = "",
) -> Response:
    """Người nhận xác nhận tiền đã về: đủ như người trả báo, hoặc đúng số vừa gõ."""
    reported = expense_service.get_bill(session, user.id, group_id, group_expense_id).amount
    try:
        received = None if is_full else Money.parse(amount, "VND")
        settlement = receipts.confirm_receipt(session, user, group_id, group_expense_id, received)
    except MoneyError:
        error = "Viết số tiền như 50.000, 50k hoặc 1tr2"
    except receipts.ReceiptError as problem:
        error = str(problem)
    else:
        if settlement.amount_minor != reported.amount_minor:
            background.add_task(send_push, *corrected_payment_push(session, user, settlement))
        return _finish_without_message(request, group_id)
    return _bill_response(request, session, user, group_id, group_expense_id, amount, error)


@router.post("/{group_id}/reminders")
def remind_debtors(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
) -> Response:
    reminded = reminders.remind_debtors(session, user, group_id)
    for push in reminder_pushes(session, user, group_id, reminded):
        background.add_task(send_push, *push)
    return _finish_without_message(request, group_id)


# ---------- Tài khoản nhận tiền, thêm ngay tại đây thay vì phải tìm trong Hồ sơ ----------


def _bank_account_response(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    bank_account: BankAccountInput,
    errors: dict[str, str],
) -> HTMLResponse:
    return _slip_response(
        request,
        "groups/bank_account.html",
        {
            "group_id": group_id,
            "group_name": service.get_group(session, user.id, group_id).name,
            "bank_account": bank_account,
            "account_qr": make_account_qr(bank_account),
            "banks": BANKS.values(),
            "errors": errors,
        },
        has_problem=bool(errors),
    )


@router.get("/{group_id}/bank-account", response_class=HTMLResponse)
def bank_account_page(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    saved = get_bank_account_input(session, user.id)
    return _bank_account_response(request, session, user, group_id, saved, {})


@router.post("/{group_id}/bank-account")
def update_bank_account(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    bank_code: Annotated[str, Form()] = "",
    account_number: Annotated[str, Form()] = "",
    holder_name: Annotated[str, Form()] = "",
) -> Response:
    service.get_group(session, user.id, group_id)  # người ngoài nhận 404 trước khi lưu
    try:
        save_bank_account(session, user, bank_code, account_number, holder_name)
    except InvalidBankAccountError as error:
        typed = BankAccountInput(bank_code, account_number, holder_name)
        return _bank_account_response(request, session, user, group_id, typed, error.messages)
    return _finish_without_message(request, group_id)


# ---------- Danh sách, và cột tổng trong cuộc trò chuyện ----------


@router.get("/{group_id}/expenses", response_class=HTMLResponse)
def expenses_page(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    before: int | None = None,
) -> HTMLResponse:
    """Số nợ và mọi hóa đơn. `?before=120` xem các khoản ghi trước khoản số 120."""
    return templates.TemplateResponse(
        request,
        "groups/expenses.html",
        {
            **_overview_context(session, user, group_id),
            "group_name": service.get_group(session, user.id, group_id).name,
            "page": expense_service.list_expenses(session, user.id, group_id, before),
            "is_older_page": bool(before),
            "month_total": expense_service.get_month_total(
                session, user.id, group_id, logical_today_for(user)
            ),
        },
    )


@router.get("/{group_id}/partials/expenses", response_class=HTMLResponse)
def expense_sheet(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "groups/_expense_sheet.html", _overview_context(session, user, group_id)
    )
