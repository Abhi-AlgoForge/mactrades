import base64
import json
import multiprocessing
import os
import pprint
import threading
import re
import traceback
import requests
from openai import OpenAI
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, CallbackContext
from bitget_trader import open_new_trade
from dotenv import load_dotenv
import logging

# Configure logging
logger = logging.getLogger(__name__)  # Get a logger specific to this module
logger.setLevel(logging.INFO)  # Set the log level

# Create a file handler which logs even debug messages
fh = logging.FileHandler('bot.log')
fh.setLevel(logging.INFO)

# Create formatter and add it to the handlers
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
fh.setFormatter(formatter)

# Add the handler to the logger
logger.addHandler(fh)

# Prevent the logger from propagating messages to the root logger
logger.propagate = False

load_dotenv()
gpt_api_key = os.getenv("GPT_API_KEY")
TOKEN = os.getenv("TOKEN")

IMAGE_DIR = 'images'
os.makedirs(IMAGE_DIR, exist_ok=True)


def send_telegram_msg(msg: str):
    try:
        requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage?chat_id=-1002030591652&text={msg}')
        logger.info(f"Message sent: {msg}")  # Log the message sent
    except Exception as e:
        logger.error(f"Failed to send message: {e}")  # Log the error if sending fails


def check_for_digit(_string):
    if _string and any(char.isdigit() for char in _string):
        return re.sub(r'[^\d.]', '', _string)
    return None


def get_dict(_string):
    try:
        start_index = _string.find('{')
        end_index = _string.rfind('}') + 1
        if start_index != -1 and end_index != -1:
            json_str = _string[start_index:end_index]
            return json.loads(json_str)
    except json.JSONDecodeError as e:
        logger.error(f"Error decoding JSON: {e}")  # Log the JSON decoding error
    return None


async def echo(update: Update, context: CallbackContext) -> None:
    if update.channel_post:
        _config = read_config()
        verified_dict = None
        do_not_check = False
        try:
            curr_tg_id = update.channel_post.chat.id
            logger.info(f"Got new Post on channel {curr_tg_id}")

            configs = []
            if int(_config['tg_id']) == curr_tg_id:
                configs.append(_config)

            for usr in _config['users']:
                if os.path.exists(f"{usr['userId']}.json"):
                    with open(f"{usr['userId']}.json", "r") as f:
                        temp_js = json.load(f)
                        if int(temp_js['tg_id']) == curr_tg_id:
                            configs.append(temp_js)

            for config in configs:
                if config['bot_stat'].lower() == "off":
                    continue

                post_caption = update.channel_post.caption

                do_trade = True
                if config['blacklist_keywords']:
                    blacklist_keywords = config['blacklist_keywords'].split("\n")
                    for word in blacklist_keywords:
                        if word:
                            if word.lower() in post_caption.lower():
                                do_trade = False

                # if "setup" not in post_caption.lower() and "set-up" not in post_caption.lower():
                #     do_trade = False

                if "update" in post_caption:
                    do_trade = False

                if verified_dict and do_trade:
                    threading.Thread(target=open_new_trade, args=(verified_dict['entry'], True, verified_dict['sl'], verified_dict['sl_found'], verified_dict['tps'],
                                                                  verified_dict['tp_found'], config['tp_mode'], int(config['lev'].replace("%", "")),
                                                                  verified_dict['sym'], config['margin_mode'], verified_dict['side'], float(config['risk'].replace("%", "")),
                                                                  config['api_key'], config['api_sec'], config['api_passphrase'], config['min_bal'],
                                                                  [int(k) / 100 for k in config['tp_qty_per']])).start()
                elif not do_not_check:
                    if post_caption and do_trade:
                        if update.channel_post.photo and update.channel_post.photo[-1] and ('update' not in post_caption.lower()):
                            file_id = update.channel_post.photo[-1].file_id
                            photo_file = await context.bot.get_file(file_id)
                            await photo_file.download_to_drive(os.path.join(IMAGE_DIR, f"{file_id}.jpg"))
                            do_try = 0
                            while do_try < 3:
                                do_try += 1
                                msg = get_gpt_opinion(post_caption, file_id)
                                msg = msg.replace("#", "").replace("$", "")
                                if msg:
                                    extracted_dict = get_dict(msg)

                                    if extracted_dict:
                                        send_telegram_msg(msg)
                                        did_it_trade, verified_dict = check_n_trade(extracted_dict, config, file_id)
                                        if did_it_trade:
                                            do_try = 7
                                        else:
                                            verified_dict = None
                            if do_try >= 2:
                                do_not_check = True
                            if os.path.exists(f"images/{file_id}.jpg"):
                                os.remove(f"images/{file_id}.jpg")

        except Exception as e:
            logger.error(traceback.format_exc())  # Log the traceback of any caught exception
    else:
        logger.info("Not a post")


def read_config():
    with open('config.json', 'r') as f:
        conf = json.load(f)
        return conf


def extract_entry_price(ex_dict):
    if 'Entry Price' in ex_dict:
        if isinstance(ex_dict['Entry Price'], dict):
            if isinstance(ex_dict['Entry Price'][list(ex_dict['Entry Price'].keys())[0]], str):
                result = check_for_digit(ex_dict['Entry Price'][list(ex_dict['Entry Price'].keys())[0]])
                if result:
                    entry_price = float(result)
                    is_entry_found = True
                else:
                    entry_price = None
                    is_entry_found = False
            elif isinstance(ex_dict['Entry Price'][list(ex_dict['Entry Price'].keys())[0]], float) or isinstance(ex_dict['Entry Price'][list(ex_dict['Entry Price'].keys())[0]], int):
                entry_price = ex_dict['Entry Price'][list(ex_dict['Entry Price'].keys())[0]]
                is_entry_found = True
            else:
                entry_price = None
                is_entry_found = False

        elif isinstance(ex_dict['Entry Price'], list):
            if isinstance(ex_dict['Entry Price'][0], str):
                result = check_for_digit(ex_dict['Entry Price'][0])
                if result:
                    entry_price = float(result)
                    is_entry_found = True
                else:
                    entry_price = None
                    is_entry_found = False
            elif isinstance(ex_dict['Entry Price'][0], float) or isinstance(ex_dict['Entry Price'][0], int):
                entry_price = ex_dict['Entry Price'][0]
                is_entry_found = True
            else:
                entry_price = None
                is_entry_found = False

        elif isinstance(ex_dict['Entry Price'], str):
            if '-' in ex_dict['Entry Price']:
                spt = ex_dict['Entry Price'].split('-')
                r1 = check_for_digit(spt[0])
                r2 = check_for_digit(spt[1])
                result = (float(r1) + float(r2)) / 2
            else:
                result = check_for_digit(ex_dict['Entry Price'])

            if result:
                entry_price = float(result)
                is_entry_found = True
            else:
                entry_price = None
                is_entry_found = False
        elif isinstance(ex_dict['Entry Price'], float) or isinstance(ex_dict['Entry Price'], int):

            entry_price = float(ex_dict['Entry Price'])
            is_entry_found = True
        else:
            entry_price = None
            is_entry_found = False
    else:
        entry_price = None
        is_entry_found = False
    return entry_price, is_entry_found


def extract_sl_price(ex_dict, config, sym):
    if "Stop Loss Price" in ex_dict:
        if isinstance(ex_dict["Stop Loss Price"], str):
            result = check_for_digit(ex_dict["Stop Loss Price"])
            if result:
                is_sl_found = True
                sl = float(result)
            else:
                if config['stop_loss'] == '0':
                    return False, ''
                else:
                    is_sl_found = False
                    sl = float(config['stop_loss'].replace("%", ""))

        elif isinstance(ex_dict["Stop Loss Price"], float) or isinstance(ex_dict["Stop Loss Price"], str):
            sl = float(ex_dict["Stop Loss Price"])
            is_sl_found = True
        else:
            if config['stop_loss'] == '0':
                return True, ''
            else:
                is_sl_found = False
                sl = float(config['stop_loss'].replace("%", ""))
    else:
        if config['stop_loss'] == '0':
            return False, ''
        else:
            is_sl_found = False
            sl = float(config['stop_loss'].replace("%", ""))

    return is_sl_found, sl


def check_n_trade(ex_dict, config, f_id):
    # config = read_config()

    if 'Symbol' in ex_dict:
        sym = ex_dict['Symbol'].replace("/", "").replace("USDT", "") + "USDT"
    else:
        return False, ''

    entry_price, is_entry_found = extract_entry_price(ex_dict)

    if not is_entry_found:
        if 'market' not in ex_dict['Entry Price'] and 'CMP' not in ex_dict['Entry Price']:
            response = get_gpt_entry_opinion(f_id)
            entry_extracted_dict = get_dict(response)
            entry_price, is_entry_found = extract_entry_price(entry_extracted_dict)
            if not is_entry_found:
                send_telegram_msg(f"Couldn't find entry price for the trade {sym}! Sorry")
                return False, ''

    tps = []
    is_tp_found = True
    if "Take Profit Levels" in ex_dict:
        if isinstance(ex_dict["Take Profit Levels"], dict):
            for key, val in ex_dict["Take Profit Levels"].items():
                if isinstance(val, str):
                    result = check_for_digit(val)
                    if result:
                        tps.append(float(result))
                    else:
                        return False, ''
                elif isinstance(val, float) or isinstance(val, int):
                    tps.append(float(val))
                else:
                    return False, ''
        elif isinstance(ex_dict["Take Profit Levels"], list):
            for val in ex_dict["Take Profit Levels"]:
                if isinstance(val, str):
                    result = check_for_digit(val)
                    if result:
                        tps.append(float(result))
                    else:
                        return False, ''
                elif isinstance(val, float) or isinstance(val, int):
                    tps.append(float(val))
                else:
                    return False, ''
        elif isinstance(ex_dict["Take Profit Levels"], str):
            if '-' in ex_dict["Take Profit Levels"]:
                spt = ex_dict["Take Profit Levels"].split("-")
                for j in spt:
                    tmp_tp = check_for_digit(j)
                    if tmp_tp:
                        tps.append(float(tmp_tp))
            else:
                result = check_for_digit(ex_dict["Take Profit Levels"])
                if result:
                    tps.append(float(result))
                else:
                    return False, ''
        elif isinstance(ex_dict["Take Profit Levels"], float) or isinstance(ex_dict["Take Profit Levels"], int):
            tps.append(float(ex_dict["Take Profit Levels"]))
        else:
            return False, ''
    else:
        if all(element == "0" for element in config['tp_per']):
            return False, ''
        else:
            is_tp_found = False
            tps = [ele.replace("%", "") for ele in config['tp_per']]

    is_sl_found, sl = extract_sl_price(ex_dict, config, sym)
    if not is_sl_found:
        send_telegram_msg(f"<!> WARNING Default SL has been set <!>\n{sym}")

    if "Order Side" in ex_dict:
        if 'buy' in ex_dict['Order Side'].lower() or 'long' in ex_dict['Order Side'].lower():
            side = 'buy'
        elif 'sell' in ex_dict['Order Side'].lower() or 'short' in ex_dict['Order Side'].lower():
            side = 'sell'
        else:
            return False, ''
    else:
        return False, ''
    multiprocessing.Process(target=open_new_trade, args=(entry_price, is_entry_found, sl, is_sl_found, tps,
                                                         is_tp_found, config['tp_mode'], int(config['lev'].replace("%", "")),
                                                         sym, config['margin_mode'], side, float(config['risk'].replace("%", "")),
                                                         config['api_key'], config['api_sec'], config['api_passphrase'],
                                                         config['min_bal'], [int(k) / 100 for k in config['tp_qty_per']])).start()
    return True, {'entry': entry_price, 'sl_found': is_sl_found, 'sl': sl, 'tp_found': is_tp_found, 'tps': tps, 'sym': sym, 'side': side}


def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')


def get_gpt_entry_opinion(file_id):
    client = OpenAI(api_key=gpt_api_key)

    text = f"Analyze following Image and try to find entry price, if you find it just reply dict {{Entry Price}}, nothing else needed"

    completion = client.chat.completions.create(
        max_tokens=500,
        model="gpt-4-vision-preview",
        messages=[
            {"role": "user", "content": [
                {
                    "type": "text",
                    "text": text
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{encode_image(f'images/{file_id}.jpg')}"
                    }
                }
            ]
             }
        ]
    )
    return completion.choices[0].message.content


def get_gpt_opinion(cap, file_id):
    client = OpenAI(api_key=gpt_api_key)

    # if try_time == 1:
    #     text = f"Analyze following Caption and image, then Extract dict of {{Symbol, Order Side, Entry Price, Take Profit Levels, Stop Loss Price}}, just reply dict and don't add any extra keys or if you don't find float value for any key then don't add that key \n{cap}"
    # if try_time >= 2:
    text = (f"Analyze following Caption and image, then Extract dict of "
            f"{{Symbol, Order Side, Entry Price, Take Profit Levels, Stop Loss Price}},"
            f" just reply dict and check tp levels specifically in image if not available in caption, setup diagram will have them"
            f" If you don't find value for key then specify NA only \n{cap}")

    completion = client.chat.completions.create(
        max_tokens=500,
        model="gpt-4-vision-preview",
        messages=[
            {"role": "user", "content": [
                {
                    "type": "text",
                    "text": text
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{encode_image(f'images/{file_id}.jpg')}"
                    }
                }
            ]
             }
        ]
    )
    return completion.choices[0].message.content


def main() -> None:
    application = Application.builder().token(token=TOKEN).build()
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, echo))
    application.add_handler(MessageHandler(filters.PHOTO, echo))

    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
