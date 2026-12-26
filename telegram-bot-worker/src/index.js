import { Hono } from 'hono';

const app = new Hono();

const BTN_ORDERS = '📦 سفارش‌های من';
const BTN_CUSTOM_ORDERS = '✨ سفارش‌های اختصاصی من';
const BTN_SHOP_LINK = '🛍️ ورود به فروشگاه';
const BTN_REFRESH_MENU = '🔄 بروزرسانی منو';

// دکمه‌های مدیریتی و کارگاه بر اساس سطح دسترسی
const BTN_STAFF_PENDING_ORDERS = '📋 سفارش‌های منتظر تایید';
const BTN_STAFF_PENDING_CUSTOM = '🎨 اختصاصی‌های منتظر بررسی';
const BTN_WORKSHOP_ORDERS = '🏭 سفارش‌های کارگاه من';
const BTN_ADMIN_STATS = '📊 آمار کل فروشگاه';
const BTN_PANEL_LINK = '⚙️ پنل مدیریت';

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

function buildRoleKeyboard(perms) {
  const rows = [[{ text: BTN_ORDERS }, { text: BTN_CUSTOM_ORDERS }]];

  if (perms) {
    const staffRow = [];
    if (perms.can_manage_orders || perms.is_admin) {
      staffRow.push({ text: BTN_STAFF_PENDING_ORDERS });
    }
    if (perms.can_manage_custom_orders || perms.is_admin) {
      staffRow.push({ text: BTN_STAFF_PENDING_CUSTOM });
    }
    if (staffRow.length) {
      rows.push(staffRow);
    }

    if (perms.is_workshop) {
      rows.push([{ text: BTN_WORKSHOP_ORDERS }]);
    }

    if (perms.is_admin) {
      rows.push([{ text: BTN_ADMIN_STATS }, { text: BTN_PANEL_LINK }]);
    } else if (perms.has_panel_access) {
      rows.push([{ text: BTN_PANEL_LINK }]);
    }
  }

  rows.push([{ text: BTN_SHOP_LINK }, { text: BTN_REFRESH_MENU }]);
  return {
    keyboard: rows,
    resize_keyboard: true,
  };
}

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

async function callTelegramApi(method, payload, botToken) {
  const res = await fetch(`https://api.telegram.org/bot${botToken}/${method}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json().catch(() => ({}));
}

async function sendTelegramMessage(chat_id, text, botToken, options = {}) {
  const payload = {
    chat_id,
    text,
    parse_mode: 'HTML',
  };

  if (options.removeKeyboard) {
    payload.reply_markup = { remove_keyboard: true };
  } else if (options.reply_markup) {
    payload.reply_markup = options.reply_markup;
  } else if (options.keyboard) {
    payload.reply_markup = options.keyboard;
  }

  return callTelegramApi('sendMessage', payload, botToken);
}

async function fetchUserProfile(apiBase, secret, chat_id) {
  try {
    const res = await fetch(`${apiBase}/telegram/me/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ secret, chat_id }),
    });
    if (!res.ok) return null;
    const data = await res.json();
    return data.ok ? data : null;
  } catch {
    return null;
  }
}

app.get('/', (c) => c.text('DastPardaz Shop Telegram Bot Worker is running.'));

app.post('/', async (c) => {
  const BOT_TOKEN = c.env.TELEGRAM_BOT_TOKEN;
  const DJANGO_API_URL = (c.env.DJANGO_API_URL_VAR || '').replace(/\/$/, '');
  const DJANGO_SECRET = c.env.DJANGO_SECRET_VAR;
  const SHOP_URL = (c.env.SHOP_URL || DJANGO_API_URL || '').replace(/\/$/, '');

  try {
    const body = await c.req.json();

    // ۰) هندل کردن دکمه‌های شیشه‌ای (مثلاً تایید سریع سفارش توسط ادمین/فروش)
    if (body.callback_query) {
      const cq = body.callback_query;
      const cqData = String(cq.data || '');
      const chat_id = cq.message?.chat?.id;
      const message_id = cq.message?.message_id;

      if (cqData.startsWith('confirm_order:') && chat_id) {
        const orderCode = cqData.split(':', 2)[1];
        try {
          const res = await fetch(`${DJANGO_API_URL}/telegram/staff/order-action/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              secret: DJANGO_SECRET,
              chat_id,
              order_code: orderCode,
              action: 'confirm',
            }),
          });
          const data = await res.json().catch(() => ({}));
          if (res.ok && data.ok) {
            const alertText = data.already_updated
              ? `سفارش ${orderCode} قبلاً به وضعیت «${data.status_display}» تغییر یافته است.`
              : `✅ سفارش ${orderCode} تایید شد و به خریدار اطلاع داده شد.`;
            await callTelegramApi('answerCallbackQuery', {
              callback_query_id: cq.id,
              text: alertText,
              show_alert: true,
            }, BOT_TOKEN);
            if (message_id) {
              await callTelegramApi('editMessageReplyMarkup', {
                chat_id,
                message_id,
                reply_markup: {
                  inline_keyboard: [[{ text: `✅ ${data.status_display}`, url: `${SHOP_URL}/panel/orders/` }]],
                },
              }, BOT_TOKEN);
            }
          } else {
            await callTelegramApi('answerCallbackQuery', {
              callback_query_id: cq.id,
              text: res.status === 403 ? 'شما دسترسی تایید سفارش ندارید.' : 'خطا در تایید سفارش.',
              show_alert: true,
            }, BOT_TOKEN);
          }
        } catch (err) {
          console.error('Callback error:', err);
          await callTelegramApi('answerCallbackQuery', {
            callback_query_id: cq.id,
            text: 'خطا در ارتباط با سرور.',
            show_alert: true,
          }, BOT_TOKEN);
        }
      } else {
        await callTelegramApi('answerCallbackQuery', { callback_query_id: cq.id }, BOT_TOKEN);
      }
      return c.text('OK');
    }

    const message = body.message;
    if (!message) {
      return c.text('OK');
    }

    const chat_id = message.chat.id;
    const text = (message.text || '').trim();

    // ۱) شروع (/start) و دریافت یا تازه‌سازی منو بر اساس نقش کاربر
    if (text === '/start' || text === BTN_REFRESH_MENU) {
      const profile = await fetchUserProfile(DJANGO_API_URL, DJANGO_SECRET, chat_id);
      if (profile) {
        const kb = buildRoleKeyboard(profile.permissions);
        const roleLabel = profile.permissions?.role_display || 'کاربر';
        await sendTelegramMessage(
          chat_id,
          `سلام <b>${escapeHtml(profile.full_name)}</b> 👋\nنقش فعلی شما: <b>${escapeHtml(roleLabel)}</b>\n\nمنوی اختصاصی شما بر اساس دسترسی‌هایتان به‌روزرسانی شد:`,
          BOT_TOKEN,
          { keyboard: kb }
        );
        return c.text('OK');
      }

      const keyboard = {
        keyboard: [[{ text: '📱 ارسال شماره موبایل من', request_contact: true }]],
        resize_keyboard: true,
        one_time_keyboard: true,
      };
      await sendTelegramMessage(
        chat_id,
        'سلام! به بات رسمی <b>دست پرداز شاپ</b> خوش آمدید 🎨\n\nبرای اتصال حساب کاربری (خریدار، مدیر یا کارگاه) و استفاده از امکانات بات، لطفاً شماره موبایل ثبت‌شده در سایت را با دکمه زیر ارسال کنید.',
        BOT_TOKEN,
        { keyboard }
      );
      return c.text('OK');
    }

    // ۲) دریافت شماره موبایل و اتصال به سایت + نمایش منوی متناسب با نقش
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
          const data = await res.json();
          const kb = buildRoleKeyboard(data.permissions);
          const roleLabel = data.permissions?.role_display || 'خریدار';
          await sendTelegramMessage(
            chat_id,
            `✅ شماره موبایل شما با موفقیت به حساب <b>${escapeHtml(data.full_name)}</b> (${escapeHtml(roleLabel)}) متصل شد.\n\nاز منوی پایین می‌توانید گزینه‌های متناسب با دسترسی خود را انتخاب کنید.`,
            BOT_TOKEN,
            { keyboard: kb }
          );
        } else if (res.status === 404) {
          await sendTelegramMessage(
            chat_id,
            `❌ این شماره موبایل در دست پرداز شاپ ثبت نشده است.\nاگر خریدار هستید ابتدا وارد سایت شوید و اگر مدیر یا کارگاه هستید شماره موبایل را در پنل مدیریت ← «اتصال تلگرام من» ثبت کنید:\n${escapeHtml(SHOP_URL)}`,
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

    const profile = await fetchUserProfile(DJANGO_API_URL, DJANGO_SECRET, chat_id);
    if (!profile) {
      await sendTelegramMessage(chat_id, 'ابتدا با دستور /start شماره موبایل خود را متصل کنید.', BOT_TOKEN);
      return c.text('OK');
    }
    const roleKb = buildRoleKeyboard(profile.permissions);

    // ۳) سفارش‌های شخصی من (برای همه)
    if (text === BTN_ORDERS || text === '/orders') {
      try {
        const res = await fetch(`${DJANGO_API_URL}/telegram/my-orders/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
        });
        const data = await res.json();
        if (!data.ok || !data.orders?.length) {
          await sendTelegramMessage(chat_id, 'شما هنوز سفارش فروشگاهی ثبت نکرده‌اید.', BOT_TOKEN, { keyboard: roleKb });
          return c.text('OK');
        }
        const lines = data.orders.slice(0, 6).map((o) => {
          let block = `📦 <b>سفارش ${escapeHtml(o.order_code)}</b>\nوضعیت: ${escapeHtml(o.status_display)}\nمبلغ: ${formatToman(o.total_amount)}`;
          if (o.tracking_code) block += `\n🔖 کد رهگیری پستی: <code>${escapeHtml(o.tracking_code)}</code>`;
          if (o.buyer_message) block += `\n💬 ${escapeHtml(o.buyer_message)}`;
          return block;
        });
        await sendTelegramMessage(
          chat_id,
          `<b>آخرین سفارش‌های شما:</b>\n\n${lines.join('\n\n━━━━━━━━━━\n\n')}`,
          BOT_TOKEN,
          { keyboard: roleKb }
        );
      } catch (err) {
        console.error('Error fetching orders:', err);
        await sendTelegramMessage(chat_id, '❌ خطا در دریافت اطلاعات سفارش‌ها.', BOT_TOKEN, { keyboard: roleKb });
      }
      return c.text('OK');
    }

    // ۴) سفارش‌های اختصاصی من (برای همه)
    if (text === BTN_CUSTOM_ORDERS || text === '/custom') {
      try {
        const res = await fetch(`${DJANGO_API_URL}/telegram/my-custom-orders/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
        });
        const data = await res.json();
        if (!data.ok || !data.custom_orders?.length) {
          await sendTelegramMessage(chat_id, 'شما هنوز سفارش اختصاصی ثبت نکرده‌اید.', BOT_TOKEN, { keyboard: roleKb });
          return c.text('OK');
        }
        const lines = data.custom_orders.slice(0, 6).map((co) => {
          let block = `✨ <b>${escapeHtml(co.request_code)} — ${escapeHtml(co.title)}</b>\nوضعیت: <b>${escapeHtml(co.status_display)}</b>`;
          if (co.quoted_price) block += `\n💰 قیمت اعلام‌شده: ${formatToman(co.quoted_price)}`;
          if (co.estimated_days) block += `\n⏱ زمان ساخت: ${co.estimated_days} روز`;
          if (co.tracking_code) block += `\n🔖 کد رهگیری پستی: <code>${escapeHtml(co.tracking_code)}</code>`;
          if (co.admin_response) block += `\n💬 پیام سایت: ${escapeHtml(co.admin_response)}`;
          return block;
        });
        await sendTelegramMessage(
          chat_id,
          `<b>سفارش‌های اختصاصی شما:</b>\n\n${lines.join('\n\n━━━━━━━━━━\n\n')}`,
          BOT_TOKEN,
          { keyboard: roleKb }
        );
      } catch (err) {
        console.error('Error fetching custom orders:', err);
        await sendTelegramMessage(chat_id, '❌ خطا در دریافت سفارش‌های اختصاصی.', BOT_TOKEN, { keyboard: roleKb });
      }
      return c.text('OK');
    }

    // ۵) سفارش‌های منتظر تایید (برای ادمین کل و مدیران سفارش)
    if (text === BTN_STAFF_PENDING_ORDERS) {
      const res = await fetch(`${DJANGO_API_URL}/telegram/staff/pending-orders/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
      });
      if (res.status === 403) {
        await sendTelegramMessage(chat_id, '⛔ شما دسترسی مدیریت سفارش‌ها را ندارید.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      const data = await res.json();
      if (!data.ok || !data.orders?.length) {
        await sendTelegramMessage(chat_id, '✅ هیچ سفارش منتظر تاییدی وجود ندارد.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      for (const o of data.orders.slice(0, 5)) {
        const itemLines = (o.items || []).map(
          (it) => `• ${escapeHtml(it.title)}${it.variant_title ? ` (${escapeHtml(it.variant_title)})` : ''} × ${it.quantity}`
        );
        const msg =
          `📋 <b>سفارش ${escapeHtml(o.order_code)}</b> (${escapeHtml(o.status_display)})\n` +
          `👤 ${escapeHtml(o.full_name)} — <code>${escapeHtml(o.phone)}</code>\n` +
          `📍 ${escapeHtml(o.city)}\n` +
          `💰 مبلغ: <b>${formatToman(o.total_amount)}</b>\n\n` +
          itemLines.join('\n');
        await sendTelegramMessage(chat_id, msg, BOT_TOKEN, {
          reply_markup: {
            inline_keyboard: [
              [{ text: '✅ تایید سفارش', callback_data: `confirm_order:${o.order_code}` }],
              [{ text: '🔎 بررسی کامل در پنل', url: `${SHOP_URL}/panel/orders/${o.id}/` }],
            ],
          },
        });
      }
      return c.text('OK');
    }

    // ۶) سفارش‌های اختصاصی منتظر بررسی (برای ادمین کل و کارمند فروش)
    if (text === BTN_STAFF_PENDING_CUSTOM) {
      const res = await fetch(`${DJANGO_API_URL}/telegram/staff/pending-custom/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
      });
      if (res.status === 403) {
        await sendTelegramMessage(chat_id, '⛔ شما دسترسی مدیریت سفارش‌های اختصاصی را ندارید.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      const data = await res.json();
      if (!data.ok || !data.custom_orders?.length) {
        await sendTelegramMessage(chat_id, '✅ هیچ سفارش اختصاصی منتظر بررسی وجود ندارد.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      for (const co of data.custom_orders.slice(0, 5)) {
        let msg =
          `🎨 <b>${escapeHtml(co.request_code)} — ${escapeHtml(co.title)}</b>\n` +
          `👤 خریدار: ${escapeHtml(co.buyer_name)}\n` +
          `📌 وضعیت: ${escapeHtml(co.status_display)}`;
        if (co.budget_max) msg += `\n💰 سقف بودجه: ${formatToman(co.budget_max)}`;
        if (co.deadline) msg += `\n⏱ زمان مدنظر: ${escapeHtml(co.deadline)}`;
        await sendTelegramMessage(chat_id, msg, BOT_TOKEN, {
          reply_markup: {
            inline_keyboard: [[{ text: '🔎 بررسی و قیمت‌گذاری در پنل', url: `${SHOP_URL}/panel/custom-orders/${co.id}/` }]],
          },
        });
      }
      return c.text('OK');
    }

    // ۷) سفارش‌های کارگاه من (مخصوص مدیر کارگاه)
    if (text === BTN_WORKSHOP_ORDERS) {
      const res = await fetch(`${DJANGO_API_URL}/telegram/workshop/orders/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
      });
      if (res.status === 403) {
        await sendTelegramMessage(chat_id, '⛔ این بخش فقط مخصوص کارگاه‌های ثبت‌شده است.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      const data = await res.json();
      const shopOrders = data.shop_orders || [];
      const customOrders = data.custom_orders || [];
      if (!shopOrders.length && !customOrders.length) {
        await sendTelegramMessage(
          chat_id,
          `🏭 کارگاه <b>${escapeHtml(data.workshop_name)}</b>\nدر حال حاضر سفارشی برای محصولات شما ثبت نشده است.`,
          BOT_TOKEN,
          { keyboard: roleKb }
        );
        return c.text('OK');
      }

      const blocks = [];
      if (shopOrders.length) {
        blocks.push(`<b>📦 سفارش‌های فروشگاهی کارگاه «${escapeHtml(data.workshop_name)}»:</b>`);
        for (const o of shopOrders.slice(0, 6)) {
          const itemLines = o.items.map(
            (it) => `  • ${escapeHtml(it.title)}${it.variant_title ? ` (${escapeHtml(it.variant_title)})` : ''} × ${it.quantity}`
          );
          blocks.push(`🔖 <code>${escapeHtml(o.order_code)}</code> — <b>${escapeHtml(o.status_display)}</b>\n${itemLines.join('\n')}`);
        }
      }
      if (customOrders.length) {
        blocks.push(`\n<b>✨ سفارش‌های اختصاصی محول‌شده:</b>`);
        for (const co of customOrders.slice(0, 5)) {
          blocks.push(`• <code>${escapeHtml(co.request_code)}</code> — ${escapeHtml(co.title)} (${escapeHtml(co.status_display)})`);
        }
      }
      await sendTelegramMessage(chat_id, blocks.join('\n\n'), BOT_TOKEN, { keyboard: roleKb });
      return c.text('OK');
    }

    // ۸) آمار کل فروشگاه (مخصوص ادمین کل)
    if (text === BTN_ADMIN_STATS) {
      const res = await fetch(`${DJANGO_API_URL}/telegram/admin/stats/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ secret: DJANGO_SECRET, chat_id }),
      });
      if (res.status === 403) {
        await sendTelegramMessage(chat_id, '⛔ این بخش فقط مخصوص ادمین کل است.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      const data = await res.json();
      const s = data.stats || {};
      const msg =
        `📊 <b>گزارش لحظه‌ای دست پرداز شاپ</b>\n\n` +
        `👥 کل کاربران: <b>${s.users_count || 0}</b>\n` +
        `🏺 محصولات فعال: <b>${s.products_count || 0}</b>\n` +
        `🏭 کارگاه‌های فعال: <b>${s.workshops_count || 0}</b>\n` +
        `⏳ سفارش فروشگاهی منتظر تایید: <b>${s.orders_pending || 0}</b>\n` +
        `📦 سفارش در حال پردازش: <b>${s.orders_confirmed || 0}</b>\n` +
        `✨ سفارش اختصاصی منتظر بررسی: <b>${s.custom_pending || 0}</b>\n` +
        `💰 مجموع فروش پرداخت‌شده: <b>${formatToman(s.paid_revenue || 0)}</b>`;
      await sendTelegramMessage(chat_id, msg, BOT_TOKEN, {
        reply_markup: {
          inline_keyboard: [[{ text: '⚙️ ورود به پنل مدیریت', url: `${SHOP_URL}/panel/` }]],
        },
      });
      return c.text('OK');
    }

    if (text === BTN_PANEL_LINK) {
      if (!profile.permissions?.has_panel_access) {
        await sendTelegramMessage(chat_id, '⛔ شما دسترسی پنل مدیریت ندارید.', BOT_TOKEN, { keyboard: roleKb });
        return c.text('OK');
      }
      await sendTelegramMessage(
        chat_id,
        `⚙️ لینک مستقیم پنل مدیریت شما:\n${escapeHtml(SHOP_URL)}/panel/`,
        BOT_TOKEN,
        { keyboard: roleKb }
      );
      return c.text('OK');
    }

    if (text === BTN_SHOP_LINK) {
      await sendTelegramMessage(
        chat_id,
        `🛍️ برای مشاهده محصولات و ثبت سفارش اختصاصی وارد سایت شوید:\n${escapeHtml(SHOP_URL)}`,
        BOT_TOKEN,
        { keyboard: roleKb }
      );
      return c.text('OK');
    }

    await sendTelegramMessage(
      chat_id,
      'از دکمه‌های منوی پایین استفاده کنید یا برای تازه‌سازی منو /start را بزنید.',
      BOT_TOKEN,
      { keyboard: roleKb }
    );
    return c.text('OK');
  } catch (e) {
    console.error(e);
    return c.text('Internal Error', 500);
  }
});

export default app;
