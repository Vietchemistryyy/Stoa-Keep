"""Hình vẽ của biểu đồ chi tiêu cộng dồn: đổi số tiền theo ngày thành đường cong SVG.

Tọa độ nằm trong khung 100x100, gốc ở góc trên bên trái như SVG. Số thực ở đây chỉ dùng để vẽ,
không dùng để tính tiền.
"""

from dataclasses import dataclass

from stoa_keep.modules.expenses.service import DayPace, MonthStatistics


@dataclass(frozen=True)
class ChartPoint:
    pace: DayPace
    x: float
    y: float


@dataclass(frozen=True)
class PaceChart:
    points: list[ChartPoint]
    line: str
    area: str
    previous_line: str


def build_pace_chart(statistics: MonthStatistics, day_count: int) -> PaceChart | None:
    """Hai đường dùng chung một thang đo để so được với nhau.

    Trả về None khi đường chưa nói lên điều gì: tháng này chưa chi, hoặc cả hai tháng đều chưa có đủ
    3 ngày có chi (một hai điểm thì con số ở trên trang đã nói đủ).
    """
    previous_days = statistics.previous_days[:day_count]
    spending_days, previous_spending_days = (
        sum(item.spent.amount_minor > 0 for item in days)
        for days in (statistics.days, previous_days)
    )
    if spending_days == 0 or max(spending_days, previous_spending_days) < 3:
        return None
    highest = max(item.running_total.amount_minor for item in [*statistics.days, *previous_days])

    def place(days: list[DayPace]) -> list[ChartPoint]:
        return [
            ChartPoint(
                pace=item,
                x=round((item.day.day - 1) * 100 / (day_count - 1), 2),
                # Chừa 6% phía trên để nét vẽ không bị cắt
                y=round(100 - item.running_total.amount_minor * 94 / highest, 2),
            )
            for item in days
        ]

    points = place(statistics.days)
    line = _smooth_path(points)
    return PaceChart(
        points=points,
        line=line,
        area=f"{line}V100H0Z" if points else "",
        previous_line=_smooth_path(place(previous_days))
        if previous_days[-1].running_total.amount_minor
        else "",
    )


def _smooth_path(points: list[ChartPoint]) -> str:
    """Đường cong đi qua mọi điểm mà không vọt lên quá: tổng cộng dồn không bao giờ giảm nên hình
    cũng không được giảm. Độ dốc tại mỗi điểm là trung bình điều hòa của hai đoạn kề nó."""
    if not points:
        return ""
    slopes = [
        (after.y - before.y) / (after.x - before.x)
        for before, after in zip(points, points[1:], strict=False)
    ]
    tangents = [
        2 * left * right / (left + right) if left * right > 0 else 0.0
        for left, right in zip([0.0, *slopes], [*slopes, 0.0], strict=True)
    ]
    path = f"M{points[0].x} {points[0].y}"
    for index, (before, after) in enumerate(zip(points, points[1:], strict=False)):
        third = (after.x - before.x) / 3
        path += (
            f"C{before.x + third:.2f} {before.y + tangents[index] * third:.2f}"
            f" {after.x - third:.2f} {after.y - tangents[index + 1] * third:.2f}"
            f" {after.x} {after.y}"
        )
    return path
