function toggleMenu() {
    const menu = document.getElementById('navMenu');
    if (menu) {
        menu.classList.toggle('open');
    }
}

document.addEventListener('DOMContentLoaded', function () {
    // پیش‌نمایش تصویر آپلود شده در فرم سفارش اختصاصی یا محصول
    document.querySelectorAll('input[type="file"]').forEach(function (input) {
        input.addEventListener('change', function () {
            const previewId = input.dataset.preview;
            if (!previewId || !input.files || !input.files[0]) return;
            const img = document.getElementById(previewId);
            if (!img) return;
            const reader = new FileReader();
            reader.onload = function (e) {
                img.src = e.target.result;
                img.style.display = 'block';
            };
            reader.readAsDataURL(input.files[0]);
        });
    });

    // بستن خودکار پیام‌های موفقیت پس از ۷ ثانیه
    setTimeout(function () {
        document.querySelectorAll('.message.success').forEach(function (msg) {
            msg.style.opacity = '0';
            setTimeout(function () { msg.remove(); }, 300);
        });
    }, 7000);
});
