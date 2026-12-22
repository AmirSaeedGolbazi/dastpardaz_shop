import logging
from django.conf import settings
from PIL import Image
from catalog.models import Category

logger = logging.getLogger(__name__)


def analyze_custom_order_image(image_file):
    """تشخیص دسته‌بندی و پیشنهاد اولیه با استفاده از Gemini API.

    خروجی: (category_obj_or_None, ai_notes_str)
    """
    api_key = getattr(settings, 'GEMINI_API_KEY', '') or ''
    if not api_key:
        logger.warning('GEMINI_API_KEY is not configured; skipping AI analysis.')
        return None, ''

    try:
        import google.generativeai as genai
    except ImportError:
        logger.warning('google-generativeai package is not installed.')
        return None, ''

    opened_here = False
    try:
        genai.configure(api_key=api_key)
        categories_qs = list(Category.objects.filter(is_active=True))
        if not categories_qs:
            return None, ''

        hints_text = '\n'.join(
            f"- {cat.name}: {cat.ai_hint}" if cat.ai_hint else f"- {cat.name}"
            for cat in categories_qs
        )

        if getattr(image_file, 'closed', False) and hasattr(image_file, 'open'):
            image_file.open('rb')
            opened_here = True
        if hasattr(image_file, 'seek'):
            image_file.seek(0)
        image = Image.open(image_file)
        image.verify()
        if hasattr(image_file, 'seek'):
            image_file.seek(0)
        image = Image.open(image_file)
        image.load()

        model_name = getattr(settings, 'GEMINI_MODEL', 'gemini-1.5-flash') or 'gemini-1.5-flash'
        model = genai.GenerativeModel(model_name)
        prompt = f"""
تو دستیار هوشمند فروشگاه صنایع دستی «دست پرداز شاپ» هستی.
لیست دسته‌بندی‌های مجاز:
{hints_text}

تصویر را بررسی کن و پاسخ را دقیقاً در ۲ خط بده:
خط اول: فقط نام دقیق یکی از دسته‌بندی‌های بالا (اگر هیچ‌کدام مناسب نیست بنویس NONE).
خط دوم: یک توضیح کوتاه ۱ تا ۲ جمله‌ای به زبان فارسی درباره نوع اثر، متریال احتمالی و سختی ساخت.
"""
        response = model.generate_content([prompt, image])
        raw_text = (getattr(response, 'text', '') or '').strip()
        if not raw_text:
            return None, ''

        lines = [line.strip().replace('"', '') for line in raw_text.splitlines() if line.strip()]
        cat_line = lines[0] if lines else 'NONE'
        notes = ' '.join(lines[1:]) if len(lines) > 1 else ''

        detected = None
        if cat_line and cat_line != 'NONE':
            for cat in categories_qs:
                if cat.name == cat_line or cat.name in cat_line:
                    detected = cat
                    break

        return detected, notes[:600]
    except Exception:
        logger.exception('Error during Gemini custom order image analysis')
        return None, ''
    finally:
        if opened_here and hasattr(image_file, 'close'):
            image_file.close()
