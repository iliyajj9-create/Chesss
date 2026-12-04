import logging
import chess
import chess.svg
import cairosvg
import io

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = "8833009378:AAGkGC4eJivjDjfZMvgIM6LIF9G4wnoxnDI"
OWNER_ID = 8749463816

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

games = {}


def render_board(board: chess.Board, last_move=None) -> io.BytesIO:
    svg_data = chess.svg.board(board=board, lastmove=last_move, size=480)
    png_bytes = cairosvg.svg2png(bytestring=svg_data.encode("utf-8"))
    return io.BytesIO(png_bytes)


def sender_header(user) -> str:
    name = user.full_name
    if user.username:
        return f"👤 {name} (@{user.username}):"
    return f"👤 {name}:"


async def forward_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if msg is None:
        return
    chat = update.effective_chat
    if chat.id == OWNER_ID:
        return

    user = update.effective_user
    header = sender_header(user)

    try:
        if msg.text:
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=f"{header}\n{msg.text}",
            )
        else:
            caption = msg.caption or ""
            new_caption = f"{header}\n{caption}" if caption else header
            await context.bot.copy_message(
                chat_id=OWNER_ID,
                from_chat_id=chat.id,
                message_id=msg.message_id,
                caption=new_caption,
            )
    except Exception as e:
        logger.warning("forward failed: %s", e)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "سلام! برای شروع بازی، روی پیام حریفت ریپلای کن و بزن /play"
    )


async def play(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id in games:
        await update.message.reply_text("یه بازی در این گروه در حال انجامه. برای پایان دادنش /resign بزن.")
        return

    if not update.message.reply_to_message:
        await update.message.reply_text(
            "برای شروع بازی، روی پیام حریفت ریپلای کن و دوباره /play رو بزن."
        )
        return

    white_user = update.effective_user
    black_user = update.message.reply_to_message.from_user

    if white_user.id == black_user.id:
        await update.message.reply_text("نمیتونی با خودت بازی کنی! یکی دیگه رو انتخاب کن.")
        return

    board = chess.Board()
    games[chat_id] = {
        "board": board,
        "white": white_user.id,
        "black": black_user.id,
        "white_name": white_user.first_name,
        "black_name": black_user.first_name,
        "last_move": None,
    }

    photo = render_board(board)
    await update.message.reply_photo(
        photo=photo,
        caption=(
            f"بازی شروع شد!\n"
            f"⚪️ سفید: {white_user.first_name}\n"
            f"⚫️ سیاه: {black_user.first_name}\n\n"
            f"نوبت سفیده. حرکتت رو به فرمت مثل e2e4 بفرست."
        ),
    )


async def resign(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in games:
        await update.message.reply_text("بازی فعالی در این گروه نیست.")
        return
    del games[chat_id]
    await update.message.reply_text("بازی پایان یافت.")


async def handle_move(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id not in games:
        return

    text = update.message.text
    if text is None:
        return
    text = text.strip().lower()

    if not (4 <= len(text) <= 5 and text[0].isalpha()):
        return

    game = games[chat_id]
    board = game["board"]
    user_id = update.effective_user.id

    turn_user_id = game["white"] if board.turn == chess.WHITE else game["black"]
    if user_id != turn_user_id:
        return

    try:
        move = chess.Move.from_uci(text)
    except Exception:
        return

    if move not in board.legal_moves:
        await update.message.reply_text("حرکت نامعتبره. دوباره امتحان کن (مثل e2e4).")
        return

    board.push(move)
    game["last_move"] = move

    if board.is_game_over():
        result_text = game_over_text(board, game)
        photo = render_board(board, last_move=move)
        await update.message.reply_photo(photo=photo, caption=result_text)
        del games[chat_id]
        return

    turn_name = game["white_name"] if board.turn == chess.WHITE else game["black_name"]
    check_text = " (کیش!)" if board.is_check() else ""
    photo = render_board(board, last_move=move)
    await update.message.reply_photo(
        photo=photo,
        caption=f"نوبت {turn_name} شد{check_text}.",
    )


def game_over_text(board, game):
    if board.is_checkmate():
        winner = game["black_name"] if board.turn == chess.WHITE else game["white_name"]
        return f"کیش و مات! برنده: {winner} 🏆"
    if board.is_stalemate():
        return "بازی مساوی شد (پات / استیل‌میت)."
    if board.is_insufficient_material():
        return "بازی مساوی شد (مهره کافی برای مات نیست)."
    if board.is_fifty_moves():
        return "بازی مساوی شد (قانون پنجاه حرکت)."
    if board.is_repetition():
        return "بازی مساوی شد (تکرار وضعیت)."
    return "بازی تمام شد."


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(MessageHandler(filters.ALL, forward_all), group=0)

    app.add_handler(CommandHandler("start", start), group=1)
    app.add_handler(CommandHandler("play", play), group=1)
    app.add_handler(CommandHandler("resign", resign), group=1)
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_move), group=1
    )

    logger.info("Bot starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
EOF
