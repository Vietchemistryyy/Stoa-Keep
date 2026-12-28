"""Ngân hàng nhận được chuyển khoản qua mã VietQR.

Mã và BIN chép từ danh sách của VietQR (gói npm `vietqr` 1.2.0, `lib/banks.json`), chỉ giữ ngân
hàng được ghi là nhận chuyển khoản. Ví điện tử không có ở đây vì số tài khoản của ví theo cách
riêng.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Bank:
    code: str  # mã của VietQR, được lưu trong database
    name: str
    bin: str  # 6 số nhận ra ngân hàng trong mã QR


# Hai mã dễ nhầm: VCCB là BVBank (Bản Việt), BVB là BaoViet Bank (Bảo Việt)
BANKS = {
    bank.code: bank
    for bank in (
        Bank("ABB", "ABBANK", "970425"),
        Bank("ACB", "ACB", "970416"),
        Bank("VBA", "Agribank", "970405"),
        Bank("BAB", "Bac A Bank", "970409"),
        Bank("BVB", "BaoViet Bank", "970438"),
        Bank("BIDV", "BIDV", "970418"),
        Bank("VCCB", "BVBank (Bản Việt)", "970454"),
        Bank("CAKE", "Cake by VPBank", "546034"),
        Bank("CIMB", "CIMB", "422589"),
        Bank("COOPBANK", "Co-opBank", "970446"),
        Bank("EIB", "Eximbank", "970431"),
        Bank("HDB", "HDBank", "970437"),
        Bank("KBank", "KBank", "668888"),
        Bank("KLB", "KienlongBank", "970452"),
        Bank("LPB", "LPBank", "970449"),
        Bank("MB", "MB Bank", "970422"),
        Bank("MBV", "MBV", "970414"),
        Bank("MSB", "MSB", "970426"),
        Bank("NAB", "Nam A Bank", "970428"),
        Bank("NCB", "NCB", "970419"),
        Bank("OCB", "OCB", "970448"),
        Bank("PGB", "PGBank", "970430"),
        Bank("PVCB", "PVcomBank", "970412"),
        Bank("STB", "Sacombank", "970403"),
        Bank("SGICB", "SaigonBank", "970400"),
        Bank("SCB", "SCB", "970429"),
        Bank("SEAB", "SeABank", "970440"),
        Bank("SHB", "SHB", "970443"),
        Bank("SHBVN", "Shinhan Bank", "970424"),
        Bank("TCB", "Techcombank", "970407"),
        Bank("TIMO", "Timo", "963388"),
        Bank("TPB", "TPBank", "970423"),
        Bank("Ubank", "Ubank by VPBank", "546035"),
        Bank("VIB", "VIB", "970441"),
        Bank("VAB", "VietABank", "970427"),
        Bank("VIETBANK", "Vietbank", "970433"),
        Bank("VCB", "Vietcombank", "970436"),
        Bank("ICB", "VietinBank", "970415"),
        Bank("VPB", "VPBank", "970432"),
        Bank("WVN", "Woori Bank", "970457"),
    )
}
