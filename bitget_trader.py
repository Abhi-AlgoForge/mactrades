import logging
import random
import threading
import time

import requests
from dotenv import load_dotenv
import os
from bitget.exceptions import BitgetAPIException
import bitget.v2.mix.order_api as mixOrderApi
import bitget.bitget_api as baseApi



# Configure logging
logger = logging.getLogger(__name__)  # Get a logger specific to this module
logger.setLevel(logging.INFO)  # Set the log level

# Create a file handler which logs even debug messages
fh = logging.FileHandler('trader.log')
fh.setLevel(logging.INFO)

# Create formatter and add it to the handlers
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
fh.setFormatter(formatter)

# Add the handler to the logger
logger.addHandler(fh)

# Prevent the logger from propagating messages to the root logger
logger.propagate = False

load_dotenv()
TOKEN = os.getenv("TOKEN")


def send_telegram_msg(msg: str):
    try:
        requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage?chat_id=-1002030591652&text={msg}')
        logger.info(f"Message sent: {msg}")  # Log the message sent
    except Exception as e:
        logger.error(f"Failed to send message: {e}")


def match_decimal_places(x, y):
    x_dec = len(x.split('.')[1])
    return f"{y:.{x_dec}f}"


def get_limit_price():
    pass


def cal_sl(price, percent, call=0):
    if call == 0:
        return price - (price * (percent / 100))
    elif call == 1:
        return price + (price * (percent / 100))


def cal_tp(price, percent, call=0):
    if call == 0:
        return price + (price * (percent / 100))
    elif call == 1:
        return price - (price * (percent / 100))


def get_quantity(_price, _balance, _lev, _margin, _rounder):
    return round(float(((_balance * (_margin / 100)) * _lev) / _price), _rounder) if _rounder else round(float(((_balance * (_margin / 100)) * _lev) / _price))


def open_new_trade(entry, is_entry, sl, is_sl, tps, is_tp, tp_mode, lev, sym, margin_mode, side, risk, api_key, api_sec, api_pass, min_bal, odd_tps):
    order_api = mixOrderApi.OrderApi(api_key, api_sec, api_pass)
    base_api = baseApi.BitgetApi(api_key=api_key, api_secret_key=api_sec, passphrase=api_pass)

    positions = get_all_positions(base_api)
    if not positions:
        return
    for position in positions['data']:
        if position['symbol'] == sym:
            return

    mark_price = get_mark_price(base_api, sym)
    curr_bal = get_balance(base_api)

    if curr_bal < int(min_bal):
        return

    size_mul = get_coin_config(base_api, sym)
    qty_pre = len(size_mul.split('.')[1]) if '.' in size_mul else 0
    trade_qty = get_quantity(float(mark_price), curr_bal, lev, risk, qty_pre)

    logger.info(f"\n\n {entry}, {mark_price}, {curr_bal}, {size_mul}, {qty_pre}")
    if is_entry:
        limit_price = match_decimal_places(mark_price, float(entry))
    else:
        limit_price = mark_price

    if is_sl:
        sl_price = match_decimal_places(mark_price, float(sl))
        if side == 'buy':
            if sl_price > limit_price:
                sl_price = match_decimal_places(mark_price, cal_sl(float(limit_price), float(sl), 0 if 'buy' in side else 1))
        if side == 'sell':
            if sl_price < limit_price:
                sl_price = match_decimal_places(mark_price, cal_sl(float(limit_price), float(sl), 0 if 'buy' in side else 1))

    else:
        sl_price = match_decimal_places(mark_price, cal_sl(float(limit_price), float(sl), 0 if 'buy' in side else 1))

    target_prices = {}
    if tp_mode == 'even':
        tp_qty = round(trade_qty / len(tps), qty_pre) if qty_pre else round(trade_qty / len(tps))
        tp_till_now = 0
        for x, tp in enumerate(tps):
            if x+1 == len(tps):
                tp_qty = round(trade_qty - tp_till_now, qty_pre) if qty_pre else round(trade_qty - tp_till_now)
            else:
                tp_till_now += tp_qty

            if is_tp:
                target_prices[match_decimal_places(mark_price, float(tp))] = tp_qty
            else:
                target_prices[match_decimal_places(mark_price, cal_tp(limit_price, float(tp), call=0 if side == "buy" else 1))] = tp_qty
    else:
        for x, tp in enumerate(tps):
            if is_tp:
                target_prices[match_decimal_places(mark_price, float(tp))] = round(trade_qty * odd_tps[x], qty_pre) if qty_pre else round(trade_qty * odd_tps[x])
            else:
                target_prices[match_decimal_places(mark_price, cal_tp(limit_price, float(tp), call=0 if side == "buy" else 1))] = round(trade_qty * odd_tps[x], qty_pre) if qty_pre else round(trade_qty * odd_tps[x])

    change_leverage(base_api, sym, str(lev))

    try:
        params = {"symbol": sym,
                  "productType": "USDT-FUTURES",
                  "side": side,
                  "tradeSide": "open",
                  "marginCoin": "USDT",
                  'marginMode': margin_mode,
                  "orderType": "limit",
                  "price": limit_price,
                  "size": trade_qty,
                  "force": "GTC",
                  'presetStopLossPrice': sl_price}

        response = order_api.placeOrder(params)
        ord_id = response['data']['orderId']
        cli_id = response['data']['clientOid']
    except BitgetAPIException as e:
        logger.error("Error In Opening Position: %s", e.message)
        if e.code == "40892":
            send_telegram_msg(f"Can't Place order for {sym}, mini order qty {e.message}")
        return

    if ord_id and cli_id:
        try_ctr = 0
        while True:
            try:
                ord_stat = get_order_stat(base_api, ord_id, cli_id, sym)
                if ord_stat == 1:
                    send_telegram_msg(f"Positional Order Got filled...{sym}")
                    break
                elif ord_stat == 2:
                    send_telegram_msg(f"Positional Order Got Canceled...{sym}")
                    return
            except Exception as e:
                logger.error(f"Error getting order status {e}", exc_info=True)
                try_ctr += 1
                if try_ctr == 4:
                    return
            time.sleep(random.randint(10, 30))

        tp_ids = []
        for tp, qty in target_prices.items():
            time.sleep(5)
            try:
                params = {
                    "planType": 'profit_plan',
                    "symbol": sym,
                    "productType": "USDT-FUTURES",
                    "marginCoin": "USDT",
                    "holdSide": "long" if side == "buy" else "short",
                    "triggerPrice": tp,
                    "size": qty}
                response = base_api.post("/api/v2/mix/order/place-tpsl-order", params)
                logger.info(f"Placed TP order {tp}: {qty} @ {sym}")
                if not tp_ids:
                    tp_ids.append(response['data']['clientOid'])
                    tp_ids.append(response['data']['orderId'])

            except BitgetAPIException as e:
                logger.error(f"Error in placing TP {tp}: %s", e.message)

        sl_ids = get_plan_order(base_api, sym, is_sl=True)
        logger.info(f"SL ids: {sl_ids}, TP ids: {tp_ids}")
        if tp_ids and sl_ids:
            watch_for_tp1(base_api, tp_ids, sl_ids, limit_price, sym)
        else:
            send_telegram_msg(f"Not monitoring trade {sym}\nModifying TP not possible\nError: API didn't response Trade ids")


def watch_for_tp1(api, tp_ids, sl_ids, entry_price, sym):
    logger.info(f"Tp1 Monitoring started {sym}")
    try_cnt = 0
    internal_try = 0
    while True:
        try:
            time.sleep(random.randint(50, 130))
            orders = get_plan_order(api, sym, False)
            tp_status = True
            if orders:
                for _ord in orders:
                    if _ord['orderId'] == tp_ids[1] and _ord['clientOid'] == tp_ids[0]:
                        tp_status = False
                        break

            else:
                tp_status = False
                internal_try += 1
                if internal_try > 3:
                    send_telegram_msg(f"Not monitoring trade {sym}\nModifying TP not possible\nPosition doesn't exists")
                    break

            if tp_status:
                modify_plan_order(api, sl_ids[0], sl_ids[1], entry_price, sym)
                break
        except Exception as e:
            logger.error("Error: %s", str(e))
            try_cnt += 1
            if try_cnt == 5:
                send_telegram_msg(f"Not monitoring trade {sym}\nModifying TP not possible\nError: {e}")
                return


def modify_plan_order(api, cli_ord_id, ord_id, new_price, sym):
    try:
        params = {"productType": "USDT-FUTURES", "clientOid": cli_ord_id, "orderId": ord_id,
                  "triggerPrice": new_price, "triggerType": "fill_price", "marginCoin": "USDT", "symbol": sym, "size": ""}

        response = api.post("/api/v2/mix/order/modify-tpsl-order", params)
        return response
    except BitgetAPIException as e:
        logger.error("error:" + e.message)


def get_all_positions(api):
    try:
        params = {"marginCoin": "USDT", "productType": "USDT-FUTURES"}
        response = api.get("/api/v2/mix/position/all-position", params)
        return response
    except BitgetAPIException as e:
        logger.error("Error in changing leverage: %s", str(e))


def change_leverage(api, sym, lev):
    try:
        params = {"marginCoin": "USDT", "productType": "USDT-FUTURES", "symbol": sym, "leverage": lev}
        response = api.get("/api/v2/mix/account/set-leverage", params)
        return response
    except BitgetAPIException as e:
        logger.error("Error: %s", str(e))


def get_plan_order(api, sym, is_sl):
    try:
        params = {"productType": "USDT-FUTURES", "planType": "profit_loss", "symbol": sym}
        response = api.get("/api/v2/mix/order/orders-plan-pending", params)
        if is_sl:
            for _ord in response['data']['entrustedList']:
                if _ord['planType'] == "loss_plan":
                    return [_ord['clientOid'], _ord['orderId']]
        else:
            return response['data']['entrustedList']

    except BitgetAPIException as e:
        logger.error("Error In getting plan Order: %s", str(e))


def cancel_order(api, sym, cli_id, ord_id):
    try:
        params = {"productType": "USDT-FUTURES", "symbol": sym, "clientOid": cli_id, "orderId": ord_id}
        response = api.post("/api/v2/mix/order/cancel-order", params)
        return response
    except BitgetAPIException as e:
        logger.error("Error In canceling order: %s", str(e))


def get_order_stat(api, ord_id, cli_id, sym):
    try:
        params = {"symbol": sym, "orderId": ord_id, "clientOid": cli_id, "productType": "USDT-FUTURES"}
        response = api.get("/api/v2/mix/order/detail", params)
        if response['data']['state'] == 'filled':
            return 1
        if response['data']['state'] == 'canceled':
            return 2
    except BitgetAPIException as e:
        logger.error("Error In getting order stat: %s", str(e))


def get_balance(api):
    try:
        params = {"symbol": "btcusdt", "marginCoin": "usdt", "productType": "USDT-FUTURES"}
        response = api.get("/api/v2/mix/account/account", params)
        return float(response['data']['available'])
    except BitgetAPIException as e:
        logger.error("Error In getting balance: %s", str(e))


def get_coin_config(api, sym):
    try:
        params = {"symbol": sym, "productType": "USDT-FUTURES"}
        response = api.get("/api/v2/mix/market/contracts", params)
        return response['data'][0]['sizeMultiplier']
    except BitgetAPIException as e:
        logger.error("Error in getting config: %s", str(e))


def get_mark_price(api, sym):
    try:
        params = {"symbol": sym, "productType": "USDT-FUTURES"}
        response = api.get("/api/v2/mix/market/symbol-price", params)
        return response['data'][0]['price']
    except BitgetAPIException as e:
        logger.error("Error in getting mark price: %s", str(e))
