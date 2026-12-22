import { Hono } from 'hono';

const app = new Hono();

const BTN_ORDERS = '📦 سفارش‌های من';
const BTN_CUSTOM_ORDERS = '✨ سفارش‌های اختصاصی من';
const BTN_SHOP_LINK = '🛍️ ورود به فروشگاه';

function normalizePhone(phone) {
  if (!phone) return null;
  const digits = String(phone).replace(/\D/g, '');
  if (digits.startsWith('0') && digits.length === 11) {
    return '98' + digits.substring(1);
  }
  if (digits.startsWith('98') && digits.length === 12) {
    return digits;
  }
  if (digits.startsWith('9') && digits.length === 10) {
    return '98' + digits;
  }
  return digits;
}

function formatToman(amount) {
  if (amount === null || amount === undefined) return '';
  return Number(amount).toLocaleString('en-US') + ' تومان';
}

function mainMenuKeyboard() {
  return {
    keyboard: [
      [{ text: BTN_ORDERS }, { text: BTN_CUSTOM_ORDERS }],
      [{ text: BTN_SHOP_LINK }],
    ],
    resize_keyboard: true,
  };
}

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

async function sendTelegramMessage(chat_id, text, botToken, options = {}) {
  const url = `https://api.telegram.org/bot${botToken}/sendMessage`;
  const payload = {
    chat_id,
    text,
    parse_mode: 'HTML',
  };

  if (options.removeKeyboard) {
    payload.reply_markup = { remove_keyboard: true };
  } else if (options.keyboard) {
    payload.reply_markup = options.keyboard;
  }

  await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

app.get('/', (c) => c.text('DastPardaz Shop Telegram Bot Worker is running.'));

app.post('/', async (c) => {
  const BOT_TOKEN = c.env.TELEGRAM_BOT_TOKEN;
  const DJANGO_API_URL = (c.env.DJANGO_API_URL_VAR || '').replace(/\/$/, '');
  const DJANGO_SECRET = c.env.DJANGO_SECRET_VAR;
  const SHOP_URL = (c.env.SHOP_URL || DJANGO_API_URL || '').replace(/\/$/, '');

  try {
    const body = await c.req.json();
    const message = body.message;
    if (!message) {
      return c.text('OK');
    }

    const chat_id = message.chat.id;
    const text = (message.text || '').trim();

    // ۱) شروع و درخواست شماره موبایل برای اتصال حساب
    if (text === '/start') {
      const keyboard = {
        keyboard: [[{ text: '📱 ارسال شماره موبایل من', request_contact: true }]],
        resize_keyboard: true,
        one_time_keyboard: true,
      };
      await sendTelegramMessage(
        chat_id,
        'سلام! به بات رسمی <b>دست پرداز شاپ</b> خوش آمدید 🎨\n\nبرای مشاهده وضعیت سفارش‌ها، دریافت کد رهگیری پستی و اطلاع از نتیجه سفارش‌های اختصاصی، لطفاً شماره موبایل خود را با دکمه زیر ارسال کنید.',
        BOT_TOKEN,
        { keyboard }
      );
      return c.text('OK');
    }

    // ۲) دریافت شماره موبایل و اتصال به سایت
    if (message.contact) {
      const normalizedPhone = normalizePhone(message.contact.phone_number);
      try {
        const res = await fetch(`${DJANGO_API_URL}/telegram/connect/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            secret: DJANGO_SECRET,
            phone_number: normalizedPhone,
            chat_id,
            username: message.from?.username || '',
            first_name: message.from?.first_name || '',
          }),
        });

        if (res.ok) {
          await sendTelegramMessage(
            chat_id,
            '✅ شماره موبایل شما با موفقیت تأیید و به حساب <b>دست پرداز شاپ</b> متصل شد.\n\nاز منوی زیر می‌توانید وضعیت سفارش‌ها و سفارش‌های اختصاصی خود را بررسی کنید.',
            BOT_TOKEN,
            { keyboard: mainMenuKeyboard() }
          );
        } else if (res.status === 404) {
          await sendTelegramMessage(
            chat_id,
            `❌ این شماره موبایل در دست پرداز شاپ ثبت نشده است.\nابتدا در سایت ثبت‌نام کنید:\n${escapeHtml(SHOP_URL)}`,
            BOT_TOKEN,
            { removeKeyboard: true }
          );
        } else {
          await sendTelegramMessage(
            chat_id,
            '❌ امکان اتصال حساب در حال حاضر وجود ندارد. لطفاً کمی بعد دوباره تلاش کنید.',
            BOT_TOKEN,
            { removeKeyboard: true }
          );
        }
      } catch (err) {
        console.error('Error connecting to Django:', err);
        await sendTelegramMessage(chat_id, '❌ خطا در ارتباط با سرور سایت.', BOT_TOKEN);
      }
      return c.text('OK');
    }

    // ۳) نمایش وضعیت سفارش‌های فروشگاهی + کد رهگیری پستی
    if (text === BTN_ORDERS || text === '/orders') {
      try {
        const res = await fetch(`${DJANGO_API_URL}/telegram/my-orders/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
        });

        if (res.status === 404) {
          await sendTelegramMessage(chat_id, 'ابتدا با دستور /start شماره موبایل خود را متصل کنید.', BOT_TOKEN);
          return c.text('OK');
        }
        const data = await res.json();
        if (!data.ok || !data.orders?.length) {
          await sendTelegramMessage(chat_id, 'شما هنوز سفارش فروشگاهی ثبت نکرده‌اید.', BOT_TOKEN, {
            keyboard: mainMenuKeyboard(),
          });
          return c.text('OK');
        }

        const lines = data.orders.slice(0, 6).map((o) => {
          let block = `📦 <b>سفارش ${escapeHtml(o.order_code)}</b>\nوضعیت: ${escapeHtml(o.status_display)}\nمبلغ: ${formatToman(o.total_amount)}`;
          if (o.tracking_code) {
            block += `\n🔖 کد رهگیری پستی: <code>${escapeHtml(o.tracking_code)}</code>`;
          }
          if (o.buyer_message) {
            block += `\n💬 ${escapeHtml(o.buyer_message)}`;
          }
          return block;
        });

        await sendTelegramMessage(
          chat_id,
          `<b>آخرین سفارش‌های شما در دست پرداز شاپ:</b>\n\n${lines.join('\n\n━━━━━━━━━━\n\n')}`,
          BOT_TOKEN,
          { keyboard: mainMenuKeyboard() }
        );
      } catch (err) {
        console.error('Error fetching orders:', err);
        await sendTelegramMessage(chat_id, '❌ خطا در دریافت اطلاعات سفارش‌ها.', BOT_TOKEN);
      }
      return c.text('OK');
    }

    // ۴) نمایش وضعیت سفارش‌های اختصاصی (تأیید/رد + قیمت اعلام‌شده)
    if (text === BTN_CUSTOM_ORDERS || text === '/custom') {
      try {
        const res = await fetch(`${DJANGO_API_URL}/telegram/my-custom-orders/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
        });

        if (res.status === 404) {
          await sendTelegramMessage(chat_id, 'ابتدا با دستور /start شماره موبایل خود را متصل کنید.', BOT_TOKEN);
          return c.text('OK');
        }
        const data = await res.json();
        if (!data.ok || !data.custom_orders?.length) {
          await sendTelegramMessage(chat_id, 'شما هنوز سفارش اختصاصی ثبت نکرده‌اید.', BOT_TOKEN, {
            keyboard: mainMenuKeyboard(),
          });
          return c.text('OK');
        }

        const lines = data.custom_orders.slice(0, 6).map((co) => {
          let block = `✨ <b>${escapeHtml(co.request_code)} — ${escapeHtml(co.title)}</b>\nوضعیت: <b>${escapeHtml(co.status_display)}</b>`;
          if (co.quoted_price) {
            block += `\n💰 قیمت اعلام‌شده: ${formatToman(co.quoted_price)}`;
          }
          if (co.estimated_days) {
            block += `\n⏱ زمان ساخت: ${co.estimated_days} روز`;
          }
          if (co.tracking_code) {
            block += `\n🔖 کد رهگیری پستی: <code>${escapeHtml(co.tracking_code)}</code>`;
          }
          if (co.admin_response) {
            block += `\n💬 پیام سایت: ${escapeHtml(co.admin_response)}`;
          }
          return block;
        });

        await sendTelegramMessage(
          chat_id,
          `<b>سفارش‌های اختصاصی شما:</b>\n\n${lines.join('\n\n━━━━━━━━━━\n\n')}`,
          BOT_TOKEN,
          { keyboard: mainMenuKeyboard() }
        );
      } catch (err) {
        console.error('Error fetching custom orders:', err);
        await sendTelegramMessage(chat_id, '❌ خطا در دریافت سفارش‌های اختصاصی.', BOT_TOKEN);
      }
      return c.text('OK');
    }

    if (text === BTN_SHOP_LINK) {
      await sendTelegramMessage(
        chat_id,
        `🛍️ برای مشاهده محصولات و ثبت سفارش اختصاصی وارد سایت شوید:\n${escapeHtml(SHOP_URL)}`,
        BOT_TOKEN,
        { keyboard: mainMenuKeyboard() }
      );
      return c.text('OK');
    }

    await sendTelegramMessage(
      chat_id,
      'از دکمه‌های منوی پایین استفاده کنید یا /start را ارسال کنید.',
      BOT_TOKEN,
      { keyboard: mainMenuKeyboard() }
    );
    return c.text('OK');
  } catch (e) {
    console.error(e);
    return c.text('Internal Error', 500);
  }
});

export default app;
