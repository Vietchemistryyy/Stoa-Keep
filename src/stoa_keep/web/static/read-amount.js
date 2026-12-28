// Đọc số tiền gõ tắt trong form hóa đơn, để vẽ sẵn tờ hóa đơn trong lúc gõ. Máy chủ vẫn đọc lại khi lưu.

// Cùng quy tắc với parse_amount_minor trong core/money.py với tiền đồng. NaN là chưa đọc được
function readAmount(text) {
  const cleaned = text.normalize("NFC").replace(/\s/g, "").toLowerCase();
  if (!cleaned) return 0;
  const thousand = "(?:k|nghìn|ngàn|nghin|ngan)";
  const million = "(?:triệu|trieu|tr)";
  const billion = "(?:tỷ|tỉ|ty)";
  const lessThanMillion = `(?:[0-9]{1,3}${thousand})?`;
  const units = `(?:${billion}(?:[0-9]{1,3}${million})?${lessThanMillion}|${million}${lessThanMillion}|${thousand})`;
  const shape = `^₫?([0-9]+(?:[.,][0-9]+)*(?:${units}(?:[0-9]{1,3}|rưỡi|ruoi)?)?)(?:đồng|vnđ|vnd|đ|₫)?$`;
  const [, shorthand] = cleaned.match(new RegExp(shape)) ?? [];
  if (!shorthand || cleaned.length > 40) return NaN;
  let amount = 0;
  let unit = 1;
  for (const [, number, word] of shorthand.matchAll(new RegExp(`([0-9.,]+|rưỡi|ruoi)(${thousand}|${million}|${billion})?`, "g"))) {
    if (amount % unit) return NaN; // đã có phần lẻ như 1,5tr thì không gõ thêm gì phía sau được
    if (word || unit === 1) {
      unit = !word ? 1 : /^(k|n)/.test(word) ? 1e3 : word.startsWith("tr") ? 1e6 : 1e9;
      amount += readNumber(number, unit);
    } else amount += Number((/^[0-9]/.test(number) ? number : "5").padEnd(3, "0")) * (unit / 1000); // 1tr2, 2 triệu rưỡi
  }
  return amount <= 1e15 ? amount : NaN;
}

// 4.500k là 4.500 nghìn, còn 4,5k là bốn nghìn rưỡi
function readNumber(number, unit) {
  const [, whole, fraction] = number.match(/^([0-9]+|[0-9]+(?:\.[0-9]{3})+(?=,)|[0-9]+(?:,[0-9]{3})+(?=\.))[.,]([0-9]+)$/) ?? [];
  const isGrouped = unit === 1 || (unit === 1e3 && /^[1-9][0-9]{0,2}[.,][0-9]{3}$/.test(number));
  const fractionDigits = Math.log10(unit);
  if (!isGrouped && fraction && fraction.length <= fractionDigits) return Number(whole.replace(/[.,]/g, "") + fraction.padEnd(fractionDigits, "0"));
  const hasBothSeparators = number.includes(".") && number.includes(",");
  if (!/^[0-9]+([.,][0-9]{3})*$/.test(number) || (!isGrouped && hasBothSeparators)) return NaN;
  return Number(number.replace(/[.,]/g, "")) * unit;
}
