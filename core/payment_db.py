class PaymentDBMixin:
    """결제 등록(record_sale), 결제 취소 내역 조회 및 취소 트랜잭션 도메인 DB 헬퍼"""

    def record_sale(self, customer_id: int, user_id: int, duration_minutes: int,
                    total_amount: int, used_point: int, earned_point: int,
                    visited_at_str: str, memo: str, cart_items: list, payments_history: list,
                    used_prepaid: int = 0, charged_prepaid: int = 0) -> bool:
        """매출 결제 완료 시 visit, visit_service, payment, point_history, prepaid_history 등록 및 고객 잔액 업데이트"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN TRANSACTION;")

            cursor.execute("SELECT COALESCE(prepaid_balance, 0) FROM customer WHERE id = ?", (customer_id,))
            cust_row = cursor.fetchone()
            curr_prepaid = cust_row[0] if cust_row else 0

            cursor.execute("""
                INSERT INTO visit (
                    customer_id, user_id, total_duration_minutes, original_amount,
                    discount_amount, used_point, used_prepaid, total_amount, visited_at
                )
                VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)
            """, (customer_id, user_id, duration_minutes, total_amount, used_point, used_prepaid, total_amount, visited_at_str))

            visit_id = cursor.lastrowid

            for item in cart_items:
                cursor.execute("""
                    INSERT INTO visit_service (visit_id, service_id, user_id, price, quantity)
                    VALUES (?, ?, ?, ?, ?)
                """, (visit_id, item["id"], user_id, item["price"], item["qty"]))

            for p in payments_history:
                cursor.execute("""
                    INSERT INTO payment (visit_id, amount, payment_method, paid_at)
                    VALUES (?, ?, ?, ?)
                """, (visit_id, p["amount"], p["method"], visited_at_str))

            if used_prepaid > 0:
                curr_prepaid = max(0, curr_prepaid - used_prepaid)
                cursor.execute("""
                    INSERT INTO prepaid_history (customer_id, visit_id, amount, type, balance_after, description)
                    VALUES (?, ?, ?, 'USE', ?, '시술 결제 선결제 잔액 차감')
                """, (customer_id, visit_id, -used_prepaid, curr_prepaid))

            if charged_prepaid > 0:
                curr_prepaid = curr_prepaid + charged_prepaid
                cursor.execute("""
                    INSERT INTO prepaid_history (customer_id, visit_id, amount, type, balance_after, description)
                    VALUES (?, ?, ?, 'CHARGE', ?, '선결제 잔액 충전 (적립금 포함)')
                """, (customer_id, visit_id, charged_prepaid, curr_prepaid))

            if used_point > 0:
                cursor.execute("""
                    INSERT INTO point_history (customer_id, visit_id, amount, type, description)
                    VALUES (?, ?, ?, 'USE', '시술 결제 포인트 사용')
                """, (customer_id, visit_id, -used_point))

            if earned_point > 0:
                cursor.execute("""
                    INSERT INTO point_history (customer_id, visit_id, amount, type, description)
                    VALUES (?, ?, ?, 'EARN', '시술 결제 일반 포인트 적립')
                """, (customer_id, visit_id, earned_point))

            cursor.execute("""
                UPDATE customer
                SET point = MAX(0, point - ? + ?),
                    prepaid_balance = MAX(0, prepaid_balance - ? + ?),
                    memo = ?,
                    updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (used_point, earned_point, used_prepaid, charged_prepaid, memo, customer_id))

            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] record_sale: {e}")
            return False
        finally:
            conn.close()

    def get_sales_cancel_list(self, query: str = "", date_str: str = "", designer_id: str = "all", limit: int = 500):
        """결제 취소 화면용 목록 조회 (JOIN 기반 고속 집계 및 검색/날짜/디자이너 필터)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            where_clauses = ["1=1"]
            params = []

            if query:
                where_clauses.append("(c.name LIKE ? OR c.phone LIKE ?)")
                q_param = f"%{query}%"
                params.extend([q_param, q_param])

            if date_str:
                where_clauses.append("strftime('%Y-%m-%d', v.visited_at) = ?")
                params.append(date_str)

            if designer_id and str(designer_id) != "all":
                where_clauses.append("v.user_id = ?")
                params.append(int(designer_id))

            where_sql = " AND ".join(where_clauses)
            limit_sql = f"LIMIT {int(limit)}" if (not date_str and not query and limit) else ""

            sql = f"""
                SELECT
                    v.id AS visit_id,
                    c.id AS customer_id,
                    c.name AS customer_name,
                    c.phone AS customer_phone,
                    COALESCE(svc_agg.services_raw, '-') AS services_raw,
                    COALESCE(pay_agg.payment_methods, '-') AS payment_methods,
                    v.total_amount,
                    strftime('%Y-%m-%d %H:%M', v.visited_at) AS visit_date,
                    COALESCE(pt_agg.earned_point, 0) AS earned_point,
                    COALESCE(pt_agg.used_point, 0) AS used_point,
                    v.total_duration_minutes,
                    COALESCE(u.name, '-') AS designer_name,
                    COALESCE(u.position, '') AS designer_position,
                    COALESCE(v.used_prepaid, 0) AS used_prepaid,
                    COALESCE(pr_agg.charged_prepaid, 0) AS charged_prepaid,
                    COALESCE(pay_agg.payment_details_raw, '-') AS payment_details_raw
                FROM visit v
                JOIN customer c ON v.customer_id = c.id
                LEFT JOIN user u ON v.user_id = u.id
                LEFT JOIN (
                    SELECT
                        vs.visit_id,
                        GROUP_CONCAT(
                            CASE
                                WHEN COALESCE(vs.quantity, 1) > 1 THEN s.name || ' (' || vs.quantity || '개)'
                                ELSE s.name
                            END, '|||'
                        ) AS services_raw
                    FROM visit_service vs
                    JOIN service s ON vs.service_id = s.id
                    GROUP BY vs.visit_id
                ) svc_agg ON svc_agg.visit_id = v.id
                LEFT JOIN (
                    SELECT
                        visit_id,
                        GROUP_CONCAT(DISTINCT payment_method) AS payment_methods,
                        GROUP_CONCAT(payment_method || '::' || amount, '|||') AS payment_details_raw
                    FROM payment
                    GROUP BY visit_id
                ) pay_agg ON pay_agg.visit_id = v.id
                LEFT JOIN (
                    SELECT
                        visit_id,
                        SUM(CASE WHEN type = 'EARN' THEN amount ELSE 0 END) AS earned_point,
                        SUM(CASE WHEN type = 'USE' THEN ABS(amount) ELSE 0 END) AS used_point
                    FROM point_history
                    GROUP BY visit_id
                ) pt_agg ON pt_agg.visit_id = v.id
                LEFT JOIN (
                    SELECT
                        visit_id,
                        SUM(CASE WHEN type = 'CHARGE' THEN amount ELSE 0 END) AS charged_prepaid
                    FROM prepaid_history
                    GROUP BY visit_id
                ) pr_agg ON pr_agg.visit_id = v.id
                WHERE {where_sql}
                ORDER BY v.visited_at DESC, v.id DESC
                {limit_sql}
            """

            cursor.execute(sql, params)
            rows = cursor.fetchall()

            result = []
            for r in rows:
                raw_services = r[4]
                if raw_services and raw_services != '-':
                    svc_list = [s.strip() for s in raw_services.split('|||') if s.strip()]
                    display_services = ", ".join(svc_list)
                else:
                    svc_list = []
                    display_services = "-"

                raw_pay_details = r[15]
                pay_detail_list = []
                if raw_pay_details and raw_pay_details != '-':
                    for entry in raw_pay_details.split('|||'):
                        if '::' in entry:
                            m_name, m_amt_str = entry.split('::', 1)
                            try:
                                m_amt = int(m_amt_str)
                                unit = "P" if m_name == "포인트" else "원"
                                pay_detail_list.append(f"{m_name} : {m_amt:,}{unit}")
                            except ValueError:
                                pay_detail_list.append(m_name.strip())
                        elif entry.strip():
                            pay_detail_list.append(entry.strip())

                dur_min = r[10] or 0
                if dur_min >= 60:
                    h = dur_min // 60
                    m = dur_min % 60
                    dur_str = f"{h}시간" if m == 0 else f"{h}시간 {m}분"
                else:
                    dur_str = f"{dur_min}분"

                d_name = r[11]
                d_pos = r[12]
                if d_name != '-' and d_pos:
                    designer_str = f"{d_name} ({d_pos})"
                else:
                    designer_str = d_name

                result.append({
                    "visit_id": r[0],
                    "customer_id": r[1],
                    "customer_name": r[2],
                    "customer_phone": r[3],
                    "services": display_services,
                    "services_list": svc_list,
                    "payment_method": r[5],
                    "payment_methods_list": pay_detail_list,
                    "total_amount": r[6],
                    "visit_date": r[7],
                    "earned_point": r[8],
                    "used_point": r[9],
                    "used_prepaid": r[13],
                    "charged_prepaid": r[14],
                    "duration_str": dur_str,
                    "designer_info": designer_str
                })
            return result
        except Exception as e:
            print(f"[DB Error] get_sales_cancel_list: {e}")
            return []
        finally:
            conn.close()

    def cancel_sale_transaction(self, visit_id: int) -> tuple[bool, str]:
        """결제 취소 트랜잭션 (일반 포인트 및 선결제 잔액 동시 원복)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN TRANSACTION;")

            cursor.execute("""
                SELECT customer_id, COALESCE(used_point, 0), COALESCE(used_prepaid, 0)
                FROM visit
                WHERE id = ?
            """, (visit_id,))
            row = cursor.fetchone()
            if not row:
                conn.rollback()
                return False, "존재하지 않는 결제 내역입니다."
            customer_id, v_used_point, v_used_prepaid = row

            cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'EARN' THEN amount ELSE 0 END), 0) AS earned,
                    COALESCE(SUM(CASE WHEN type = 'USE' THEN ABS(amount) ELSE 0 END), 0) AS used
                FROM point_history
                WHERE visit_id = ?
            """, (visit_id,))
            p_row = cursor.fetchone()
            earned_point = p_row[0] if p_row else 0
            used_point = max(v_used_point, p_row[1] if p_row else 0)

            cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'CHARGE' THEN amount ELSE 0 END), 0) AS charged,
                    COALESCE(SUM(CASE WHEN type = 'USE' THEN ABS(amount) ELSE 0 END), 0) AS used
                FROM prepaid_history
                WHERE visit_id = ?
            """, (visit_id,))
            pr_row = cursor.fetchone()
            charged_prepaid = pr_row[0] if pr_row else 0
            used_prepaid = max(v_used_prepaid, pr_row[1] if pr_row else 0)

            net_point_change = used_point - earned_point
            net_prepaid_change = used_prepaid - charged_prepaid

            cursor.execute("""
                UPDATE customer
                SET point = MAX(0, point + ?),
                    prepaid_balance = MAX(0, prepaid_balance + ?),
                    updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (net_point_change, net_prepaid_change, customer_id))

            cursor.execute("DELETE FROM visit_service WHERE visit_id = ?", (visit_id,))
            cursor.execute("DELETE FROM payment WHERE visit_id = ?", (visit_id,))
            cursor.execute("DELETE FROM point_history WHERE visit_id = ?", (visit_id,))
            cursor.execute("DELETE FROM prepaid_history WHERE visit_id = ?", (visit_id,))
            cursor.execute("DELETE FROM visit WHERE id = ?", (visit_id,))

            conn.commit()
            return True, "결제가 성공적으로 취소(삭제)되었습니다."
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] cancel_sale_transaction: {e}")
            return False, f"결제 취소 중 오류 발생: {str(e)}"
        finally:
            conn.close()