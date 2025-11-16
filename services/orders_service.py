from db import get_conn

def cancel_order(orders_id: int):
    # 以單一連線一次交易完成，避免半途失敗造成不一致
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM orders_item WHERE orders_id=%s", (orders_id,))
            cur.execute("DELETE FROM delivery WHERE orders_id=%s", (orders_id,))
            cur.execute("DELETE FROM orders WHERE orders_id=%s", (orders_id,))
        conn.commit()