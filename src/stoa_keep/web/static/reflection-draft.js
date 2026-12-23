// Giữ bản nháp bài suy ngẫm trong trình duyệt tới khi máy chủ báo đã lưu, nên mất mạng hay đóng tab
// giữa chừng không mất chữ. Khóa của bản nháp có id người dùng: người khác đăng nhập trên cùng máy
// không thấy.
document.addEventListener("alpine:init", () => {
  Alpine.data("reflectionDraft", () => ({
    notice: "",
    sentText: "",
    retryTimer: undefined,
    hasSeenConflict: false,

    get showsStatus() {
      return !this.notice;
    },

    init() {
      this.form = this.$el;
      this.retryNow = () => {
        if (this.readDraft()) this.sendAfter(0);
      };
      window.addEventListener("online", this.retryNow);
      this.restoreDraft();
    },

    destroy() {
      window.removeEventListener("online", this.retryNow);
      clearTimeout(this.retryTimer);
    },

    fields() {
      const { version, csrf_token, ...fields } = Object.fromEntries(new FormData(this.form));
      return fields;
    },

    readDraft() {
      try {
        return JSON.parse(localStorage.getItem(this.form.dataset.draftKey));
      } catch (error) {
        console.warn("Không đọc được bản nháp", error);
        return null;
      }
    },

    keepDraft() {
      const draft = { version: this.form.elements.version.value, fields: this.fields() };
      try {
        localStorage.setItem(this.form.dataset.draftKey, JSON.stringify(draft));
        return true;
      } catch (error) {
        console.warn("Trình duyệt không cho giữ bản nháp", error);
        return false;
      }
    },

    forgetDraft() {
      try {
        localStorage.removeItem(this.form.dataset.draftKey);
      } catch (error) {
        console.warn("Không xóa được bản nháp", error);
      }
    },

    // Bản nháp giữ cả số bản lúc viết, nên nếu thiết bị khác đã lưu bản mới hơn thì máy chủ sẽ hỏi lại
    restoreDraft() {
      const draft = this.readDraft();
      if (!draft) return;
      const isSame = Object.entries(draft.fields).every(([name, value]) => this.form.elements[name].value === value);
      if (isSame) {
        this.forgetDraft();
        return;
      }
      for (const [name, value] of Object.entries(draft.fields)) this.form.elements[name].value = value;
      this.form.elements.version.value = draft.version;
      this.notice = "Đã khôi phục phần bạn viết dở, đang lưu lại";
      this.sendAfter(1000);
    },

    sendAfter(delay) {
      clearTimeout(this.retryTimer);
      this.retryTimer = setTimeout(() => htmx.trigger(this.form, "submit"), delay);
    },

    noteChange() {
      this.keepDraft();
      if (!this.form.querySelector(".conflict")) this.notice = "Đang viết";
    },

    noteSending() {
      clearTimeout(this.retryTimer);
      this.sentText = JSON.stringify(this.fields());
    },

    noteAnswer(event) {
      const { xhr, successful } = event.detail;
      event.stopPropagation(); // lỗi đã hiện ngay trong form, không cần thông báo chung của trang
      if (xhr.status === 409) {
        this.notice = "";
        // Hai bản lệch nhau nằm dưới cuối form: chỉ đưa tới đó lần đầu, sau đó để người dùng tự cuộn
        if (!this.hasSeenConflict) this.form.querySelector(".conflict").scrollIntoView({ block: "nearest" });
        this.hasSeenConflict = true;
      } else if (!successful) {
        const isKept = this.keepDraft();
        this.notice = isKept
          ? "Chưa lưu được. Chữ của bạn vẫn còn trên máy này và sẽ tự lưu lại"
          : "Chưa lưu được. Hãy giữ trang này mở, app sẽ thử lại";
        this.sendAfter(15000);
      } else if (new URL(xhr.responseURL).pathname !== "/login") {
        this.hasSeenConflict = false;
        // Gõ tiếp trong lúc chờ thì phần mới vẫn là nháp, mang số bản vừa lưu
        if (JSON.stringify(this.fields()) === this.sentText) {
          this.forgetDraft();
          this.notice = "";
        } else {
          this.keepDraft();
        }
      }
    },

    useOtherVersion() {
      this.forgetDraft();
      location.reload();
    },
  }));
});
