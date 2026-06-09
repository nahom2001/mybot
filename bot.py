import os
import re
import random
import fitz  # PyMuPDF
import telebot
from telebot import types

# --- CONFIGURATION ---
API_TOKEN = '8967641979:AAEczECR0-3TzWXRwhEh3Msgn--6DRl3Uu8'
bot = telebot.TeleBot(API_TOKEN)
QUIZ_DATA = {}
SUBCATEGORIES = {}
SUBCATEGORY_QUESTIONS = {}

# Disease sub-categories under Integrated Therapy
DISEASE_SUBS = {
    "diabetes": "Diabetes Mellitus",
    "hypertension": "Hypertension",
    "tuberculosis": "Tuberculosis",
    "tb": "Tuberculosis",
    "asthma": "Asthma",
    "epilepsy": "Epilepsy / Seizure Disorders",
    "seizure": "Epilepsy / Seizure Disorders",
}

def get_category_and_sub(filename):
    name = filename.replace('.pdf', '').strip()
    lower = name.lower()
    
    # Ethiopian COC Collection - Main Category
    if any(x in lower for x in ["ethiopian coc", "coc different year", "year collection"]):
        return "Ethiopian COC Different Year Collection", None
    
    # Disease PDFs → Sub under Integrated Therapy
    for keyword, sub_name in DISEASE_SUBS.items():
        if keyword in lower:
            return "Integrated Therapy", sub_name
    
    # Integrated Therapy main file (if any)
    if "integrated therapy" in lower:
        return "Integrated Therapy", None
    
    # Normal category
    return name, None

def parse_all_pdfs():
    global QUIZ_DATA, SUBCATEGORIES, SUBCATEGORY_QUESTIONS
    QUIZ_DATA = {}
    SUBCATEGORIES = {}
    SUBCATEGORY_QUESTIONS = {}
    
    ignore_list = ["Transcript.pdf", "Resume", "Cover letter", "Plan", "calendar", "Catalogue", "Finder", "Merged"]
    pdf_files = [f for f in os.listdir('.') if f.lower().endswith('.pdf')]
    
    for file_path in pdf_files:
        if any(x.lower() in file_path.lower() for x in ignore_list):
            continue
            
        main_cat, sub_cat = get_category_and_sub(file_path)
        
        try:
            doc = fitz.open(file_path)
            full_text = ""
            for page in doc:
                full_text += page.get_text("text") + "\n"
            doc.close()
            
            blocks = re.split(r'\n(?=\d+\.\s)', "\n" + full_text)
            questions = []
            
            for block in blocks:
                if not block.strip(): continue
                
                parts = re.split(r'\n\s*Answer:', block, flags=re.IGNORECASE)
                question_block = parts[0]
                
                correct_letter = ""
                explanation = "No explanation provided."
                if len(parts) > 1:
                    ans_section = parts[1]
                    letter_match = re.search(r'\b([A-D])\b', ans_section, re.IGNORECASE)
                    if letter_match:
                        correct_letter = letter_match.group(1).upper()
                    
                    exp_match = re.search(r'Explanation:\s*(.*)', ans_section, re.DOTALL | re.IGNORECASE)
                    if exp_match:
                        explanation = exp_match.group(1).strip()
                
                q_match = re.search(r'^\d+\.\s*(.*?)(?=\n\s*[A-D]\.)', question_block, re.DOTALL)
                question_text = q_match.group(1).strip() if q_match else question_block.split('\n')[0].strip()
                
                lines = question_block.split('\n')
                clean_options = []
                seen = set()
                for line in lines:
                    line = line.strip()
                    if re.match(r'^[A-D]\.', line) and line not in seen:
                        seen.add(line)
                        clean_options.append(line)
                
                if question_text and correct_letter and len(clean_options) >= 2:
                    questions.append({
                        "q": question_text,
                        "options": clean_options,
                        "correct": correct_letter,
                        "exp": explanation
                    })
            
            if questions:
                if sub_cat:   # Disease under Integrated Therapy
                    if "Integrated Therapy" not in SUBCATEGORIES:
                        SUBCATEGORIES["Integrated Therapy"] = []
                    if sub_cat not in SUBCATEGORIES["Integrated Therapy"]:
                        SUBCATEGORIES["Integrated Therapy"].append(sub_cat)
                    
                    if sub_cat not in SUBCATEGORY_QUESTIONS:
                        SUBCATEGORY_QUESTIONS[sub_cat] = []
                    SUBCATEGORY_QUESTIONS[sub_cat].extend(questions)
                    
                    if "Integrated Therapy" not in QUIZ_DATA:
                        QUIZ_DATA["Integrated Therapy"] = []
                    QUIZ_DATA["Integrated Therapy"].extend(questions)
                    
                else:
                    QUIZ_DATA[main_cat] = questions
                
                print(f"✅ Loaded {len(questions)} questions → {sub_cat or main_cat}")
                
        except Exception as e:
            print(f"❌ Error parsing {file_path}: {e}")

# Initial load
print("--- Parsing with Integrated Therapy Sub-Categories ---")
parse_all_pdfs()

# --- BOT HANDLERS ---
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    if not QUIZ_DATA:
        bot.reply_to(message, "❌ No study materials found!")
        return
    
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    for category in sorted(QUIZ_DATA.keys()):
        markup.add(types.KeyboardButton(category))
    
    bot.send_message(
        message.chat.id, 
        "📚 **Pharmacy COC Practice Mode**\nSelect a category:", 
        reply_markup=markup
    )

@bot.message_handler(func=lambda message: message.text in QUIZ_DATA.keys())
def handle_category(message):
    category = message.text
    if category in SUBCATEGORIES and SUBCATEGORIES[category]:
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
        markup.add(types.KeyboardButton("All Questions"))
        for sub in sorted(SUBCATEGORIES[category]):
            markup.add(types.KeyboardButton(sub))
        markup.add(types.KeyboardButton("← Back to Main Menu"))
        
        bot.send_message(
            message.chat.id, 
            f"📂 **{category}**\nChoose a sub-category:", 
            reply_markup=markup
        )
    else:
        send_question(message.chat.id, category, None)

@bot.message_handler(func=lambda message: True)
def handle_subcategory(message):
    text = message.text.strip()
    if text == "← Back to Main Menu":
        send_welcome(message)
        return
    
    if text == "All Questions":
        send_question(message.chat.id, "Integrated Therapy", None)
        return
    
    # Check sub-category
    for parent, subs in SUBCATEGORIES.items():
        if text in subs:
            send_question(message.chat.id, parent, text)
            return
    
    # Normal category
    if text in QUIZ_DATA:
        send_question(message.chat.id, text, None)

def send_question(chat_id, main_category, sub_category=None):
    if sub_category and sub_category in SUBCATEGORY_QUESTIONS:
        questions = SUBCATEGORY_QUESTIONS[sub_category]
        display_cat = sub_category
    else:
        questions = QUIZ_DATA.get(main_category, [])
        display_cat = main_category if not sub_category else sub_category
    
    if not questions:
        bot.send_message(chat_id, "No questions available.")
        return
    
    question = random.choice(questions)
    q_idx = questions.index(question)
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    for opt in question['options']:
        letter_match = re.match(r'([A-D])', opt.strip())
        if letter_match:
            letter = letter_match.group(1).upper()
            cb_data = f"ans|{letter}|{main_category}|{q_idx}|{sub_category or 'none'}"
            markup.add(types.InlineKeyboardButton(opt, callback_data=cb_data))
    
    bot.send_message(
        chat_id, 
        f"📂 *Category: {display_cat}*\n\n{question['q']}", 
        reply_markup=markup, 
        parse_mode="Markdown"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('ans'))
def check_answer(call):
    parts = call.data.split('|')
    choice = parts[1]
    main_cat = parts[2]
    idx = int(parts[3])
    sub_cat = parts[4] if len(parts) > 4 and parts[4] != 'none' else None
    
    if sub_cat and sub_cat in SUBCATEGORY_QUESTIONS:
        q = SUBCATEGORY_QUESTIONS[sub_cat][idx]
    else:
        q = QUIZ_DATA[main_cat][idx]
    
    is_correct = (choice == q['correct'])
    status = "✅ **CORRECT!**" if is_correct else f"❌ **INCORRECT**\n*Correct: {q['correct']}*"
    
    response_text = (
        f"📖 *Category: {sub_cat or main_cat}*\n\n"
        f"{q['q']}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"{status}\n\n"
        f"💡 **Explanation:**\n{q['exp']}"
    )
    
    next_markup = types.InlineKeyboardMarkup()
    next_markup.add(types.InlineKeyboardButton("Next Random Question ➡️", callback_data=f"next|{main_cat}|{sub_cat or 'none'}"))
    
    bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=response_text,
        reply_markup=next_markup,
        parse_mode="Markdown"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('next'))
def next_question_callback(call):
    _, main_cat, sub_cat = call.data.split('|')
    send_question(call.message.chat.id, main_cat, sub_cat if sub_cat != 'none' else None)
    bot.answer_callback_query(call.id)

if __name__ == "__main__":
    bot.remove_webhook()
    print("✅ Bot ready with Integrated Therapy sub-categories + Ethiopian COC Collection!")
    bot.infinity_polling(skip_pending=True)
