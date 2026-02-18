import json
import pprint
from datetime import datetime

from flask import Flask, request, render_template

app = Flask(__name__)

format_data = {
    "api_key": "",
    "api_sec": "",
    "api_passphrase": "",
    "stop_loss": "",
    "risk": "",
    "tp_mode": "",
    "tp_per": [],
    "margin_mode": "",
    "lev": "",
    "min_bal": "",
    "order_mode": "",
    "tg_id": "",
    "blacklist_keywords": "",
    "bot_stat": "off"
}


@app.route('/')
def home():
    return render_template('home.htm')


@app.route('/check_login', methods=['POST'])
def check_login():
    data = request.json
    with open('config.json', 'r') as f:
        lines = json.load(f)

        if data['usr_id'] == lines['my_usr_id'] and data['pwd'] == lines['my_pwd']:
            return {"msg": "success", "usr_id": "config", "is_main": True}
        else:
            for usr in lines['users']:
                if data['usr_id'] == usr['userId'] and data['pwd'] == usr['password']:
                    return {"msg": "success", "usr_id": usr['userId'], "is_main": False}
            else:
                return {"msg": "Wrong Credentials"}


@app.route('/get_bot_stat', methods=['POST'])
def get_bot_stat():
    data = request.json
    with open(f'{data["usrID"]}.json', 'r') as f:
        conf = json.load(f)
        return conf


@app.route('/set_bot_stat', methods=['POST'])
def set_bot_stat():
    data = request.json
    with open(f'{data["userID"]}.json', 'r') as file:
        existing_data = json.load(file)

    for key, val in data["updated"].items():
        if key in existing_data:
            if key == "users":
                for tmpVal in val:
                    if tmpVal['userId'] not in [k['userId'] for k in existing_data['users']]:
                        with open(f'{tmpVal["userId"]}.json', 'w+') as f2:
                            json.dump(format_data, f2, indent=4)
                if not val:
                    existing_data[key] = val
            if val:
                existing_data[key] = val

    with open(f'{data["userID"]}.json', 'w') as file:
        json.dump(existing_data, file, indent=4)
    return {"ok": True}


if __name__ == '__main__':
    app.run(host="0.0.0.0", port=8000)

# root 149.28.171.46
# 8d_CsbV=8L{*e5R]