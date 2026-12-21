from datetime import datetime


class CustomerDBMixin:
    """고객(Customer) 관리, 동의 내역, 방문 이력·통계 및 CSV 내보내기 도메인 DB 헬퍼"""

    def get_all_customers(self):
        """활성화된(is_active=1) 고객 목록, 선결제 잔액, 포인트, 동의 상태 및 최근 방문일자 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    c.id, c.name, c.phone, c.point, COALESCE(c.prepaid_balance, 0), c.memo,
                    COALESCE(c.is_consent, 0), COALESCE(c.is_marketing_consent, 0),
                    COALESCE((
                        SELECT strftime('%Y-%m-%d', MAX(visited_at))
                        FROM visit
                        WHERE customer_id = c.id
                    ), '-') AS recent_visit_date
                FROM customer c
                WHERE c.is_active = 1
                ORDER BY c.id DESC
            """)
            rows = cursor.fetchall()
            return [{
                "id": r[0],
                "name": r[1],
                "phone": r[2],
                "point": r[3],
                "prepaid_balance": r[4],
                "memo": r[5] or "",
                "is_consent": r[6],
                "is_marketing_consent": r[7],
                "recent_visit": r[8]
            } for r in rows]
        except Exception as e:
            print(f"[DB Error] get_all_customers: {e}")
            return []
        finally:
            conn.close()

    def get_customer_prepaid_status(self, customer_id: int) -> tuple[bool, int]:
        """고객의 활성 여부(is_active == 1) 및 현재 선결제 잔액(prepaid_balance) 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT COALESCE(is_active, 0), COALESCE(prepaid_balance, 0) FROM customer WHERE id = ?",
                (int(customer_id),),
            )
            row = cursor.fetchone()
            if not row:
                return False, 0
            return (row[0] == 1), int(row[1])
        except Exception as e:
            print(f"[DB Error] get_customer_prepaid_status: {e}")
            return False, 0
        finally:
            conn.close()

    def get_consented_customers(self, query: str = ""):
        """개인정보 및 마케팅 동의서 출력 화면용 고객 목록 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            sql = """
                SELECT
                    id, name, phone, memo,
                    COALESCE(is_consent, 0),
                    CASE
                        WHEN is_consent = 1 THEN COALESCE(strftime('%Y-%m-%d', consent_at), strftime('%Y-%m-%d', created_at))
                        ELSE '-'
                    END AS consent_date,
                    COALESCE(is_marketing_consent, 0),
                    CASE
                        WHEN is_marketing_consent = 1 THEN COALESCE(strftime('%Y-%m-%d', marketing_consent_at), strftime('%Y-%m-%d', created_at))
                        ELSE '-'
                    END AS marketing_consent_date
                FROM customer
                WHERE is_active = 1
            """
            params = []
            if query:
                sql += " AND (name LIKE ? OR phone LIKE ?)"
                q_param = f"%{query}%"
                params.extend([q_param, q_param])

            sql += " ORDER BY id DESC"
            cursor.execute(sql, params)
            rows = cursor.fetchall()

            return [{
                "id": r[0],
                "name": r[1],
                "phone": r[2],
                "memo": r[3] or "",
                "is_consent": r[4],
                "consent_at": r[5] or "-",
                "is_marketing_consent": r[6],
                "marketing_consent_at": r[7] or "-"
            } for r in rows]
        except Exception as e:
            print(f"[DB Error] get_consented_customers: {e}")
            return []
        finally:
            conn.close()

    def check_phone_duplicate(self, phone: str, exclude_id: int = None) -> bool:
        """전화번호 중복 체크"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            if exclude_id is not None:
                cursor.execute(
                    "SELECT COUNT(*) FROM customer WHERE phone = ? AND id != ? AND is_active = 1",
                    (phone, int(exclude_id))
                )
            else:
                cursor.execute(
                    "SELECT COUNT(*) FROM customer WHERE phone = ? AND is_active = 1",
                    (phone,)
                )
            return cursor.fetchone()[0] > 0
        except Exception as e:
            print(f"[DB Error] check_phone_duplicate: {e}")
            return False
        finally:
            conn.close()

    def add_customer(self, name: str, phone: str, memo: str = "", is_consent: int = 1, is_marketing_consent: int = 0) -> tuple[bool, str]:
        """신규 고객 등록 (필수 동의 및 마케팅 동의 정보 함께 저장)"""
        if self.check_phone_duplicate(phone):
            return False, "이미 등록된 전화번호입니다."

        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if is_consent else None
            m_now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if is_marketing_consent else None

            cursor.execute("""
                INSERT INTO customer (name, phone, point, prepaid_balance, memo, is_consent, consent_at, is_marketing_consent, marketing_consent_at, is_active)
                VALUES (?, ?, 0, 0, ?, ?, ?, ?, ?, 1)
            """, (name, phone, memo, is_consent, now_str, is_marketing_consent, m_now_str))
            conn.commit()
            return True, ""
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] add_customer: {e}")
            return False, str(e)
        finally:
            conn.close()

    def update_customer(self, customer_id: int, name: str, phone: str, memo: str) -> tuple[bool, str]:
        """고객 정보 수정 (전화번호 중복 검증)"""
        try:
            customer_id = int(customer_id)
        except (TypeError, ValueError):
            return False, "유효하지 않은 고객 ID입니다."

        if self.check_phone_duplicate(phone, exclude_id=customer_id):
            return False, "이미 다른 고객이 사용 중인 전화번호입니다."

        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE customer
                SET name = ?, phone = ?, memo = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (name, phone, memo, customer_id))
            conn.commit()
            return True, ""
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] update_customer: {e}")
            return False, str(e)
        finally:
            conn.close()

    def update_customer_consent(self, customer_id: int, is_consent: int = 1, is_marketing_consent: int = 0) -> bool:
        """고객의 개인정보 수집 및 마케팅 동의 상태 DB 업데이트"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c_time = now_str if is_consent == 1 else None
            m_time = now_str if is_marketing_consent == 1 else None

            cursor.execute("""
                UPDATE customer
                SET is_consent = ?, consent_at = ?,
                    is_marketing_consent = ?, marketing_consent_at = ?,
                    updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (is_consent, c_time, is_marketing_consent, m_time, customer_id))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] update_customer_consent: {e}")
            return False
        finally:
            conn.close()

    def delete_customer(self, customer_id: int) -> bool:
        """고객 삭제 처리 (개인정보보호법 준수를 위한 식별정보 익명화 및 매출 데이터 보존)"""
        try:
            customer_id = int(customer_id)
        except (TypeError, ValueError):
            return False

        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE customer
                SET is_active = 0,
                    name = '(삭제된 고객)',
                    phone = '000-0000-' || printf('%04d', id),
                    memo = '',
                    point = 0,
                    prepaid_balance = 0,
                    is_consent = 0,
                    consent_at = NULL,
                    is_marketing_consent = 0,
                    marketing_consent_at = NULL,
                    updated_at = datetime('now', 'localtime')
                WHERE id = ?
            """, (customer_id,))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] delete_customer: {e}")
            return False
        finally:
            conn.close()

    def get_customer_visit_history(self, customer_id: int):
        """특정 고객 방문 이력 및 시술 항목별 선택 수량·결제 단가·소계 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    v.id,
                    c.name AS customer_name,
                    strftime('%Y-%m-%d', v.visited_at) AS visit_date,
                    v.total_amount,
                    COALESCE(u.name, '-') AS designer_name
                FROM visit v
                JOIN customer c ON v.customer_id = c.id
                LEFT JOIN user u ON v.user_id = u.id
                WHERE v.customer_id = ?
                ORDER BY v.visited_at DESC, v.id DESC
            """, (int(customer_id),))
            rows = cursor.fetchall()

            history = []
            for v_id, c_name, v_date, total_amt, d_name in rows:
                # 같은 시술이라도 단가를 다르게 결제했을 수 있으므로 (시술ID, 단가) 기준으로 그룹화
                cursor.execute("""
                    SELECT
                        s.name,
                        COALESCE(vs.price, s.price, 0) AS unit_price,
                        SUM(COALESCE(vs.quantity, 1)) AS cnt
                    FROM visit_service vs
                    JOIN service s ON vs.service_id = s.id
                    WHERE vs.visit_id = ?
                    GROUP BY s.id, COALESCE(vs.price, s.price, 0)
                    ORDER BY cnt DESC, s.name ASC
                """, (v_id,))
                svc_rows = cursor.fetchall()

                if svc_rows:
                    svc_list_str = []
                    details_list = []
                    service_items = []
                    for name, unit_price, cnt in svc_rows:
                        unit_price = int(unit_price or 0)
                        cnt = int(cnt or 1)
                        subtotal = unit_price * cnt

                        details_list.append({"name": name, "count": cnt})
                        service_items.append({
                            "name": name,
                            "unit_price": unit_price,
                            "qty": cnt,
                            "subtotal": subtotal,
                        })
                        if cnt > 1:
                            svc_list_str.append(f"{name} ({cnt}개)")
                        else:
                            svc_list_str.append(name)
                    services_str = ", ".join(svc_list_str)
                else:
                    services_str = "-"
                    details_list = []
                    service_items = []

                history.append({
                    "visit_id": v_id,
                    "customer_name": c_name,
                    "visit_date": v_date,
                    "amount": f"{total_amt:,}",
                    "services": services_str,
                    "designer": d_name,
                    "service_details": details_list,
                    "service_items": service_items,
                })
            return history
        except Exception as e:
            print(f"[DB Error] get_customer_visit_history: {e}")
            return []
        finally:
            conn.close()

    def get_customer_stats(self, customer_id: int):
        """특정 고객 방문 통계 데이터 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            c_id = int(customer_id)
            cursor.execute("""
                SELECT
                    COUNT(v.id) AS visit_count,
                    COALESCE(SUM(v.total_amount), 0) AS total_amt,
                    COALESCE(AVG(v.total_amount), 0) AS avg_amt,
                    COALESCE(SUM(
                        CASE
                            WHEN v.total_duration_minutes > 0 THEN v.total_duration_minutes
                            ELSE (SELECT COALESCE(SUM(s.duration_minutes), 0)
                                FROM visit_service vs2
                                JOIN service s ON vs2.service_id = s.id
                                WHERE vs2.visit_id = v.id)
                        END
                    ), 0) AS total_dur,
                    COALESCE(AVG(
                        CASE
                            WHEN v.total_duration_minutes > 0 THEN v.total_duration_minutes
                            ELSE (SELECT COALESCE(SUM(s.duration_minutes), 0)
                                FROM visit_service vs2
                                JOIN service s ON vs2.service_id = s.id
                                WHERE vs2.visit_id = v.id)
                        END
                    ), 0) AS avg_dur
                FROM visit v
                WHERE v.customer_id = ?
            """, (c_id,))
            stat = cursor.fetchone()

            visit_count = stat[0] if stat else 0
            total_amt = stat[1] if stat else 0
            avg_amt = int(stat[2]) if stat else 0
            total_dur = int(stat[3]) if stat else 0
            avg_dur = int(stat[4]) if stat else 0

            cursor.execute("""
                SELECT cat.id, cat.name, SUM(COALESCE(vs.quantity, 1))
                FROM visit_service vs
                JOIN visit v ON vs.visit_id = v.id
                JOIN service s ON vs.service_id = s.id
                JOIN category cat ON s.category_id = cat.id
                WHERE v.customer_id = ?
                GROUP BY cat.id
                ORDER BY SUM(COALESCE(vs.quantity, 1)) DESC, cat.id ASC
            """, (c_id,))
            pref_rows = cursor.fetchall()

            preferences = []
            for cat_id, cat_name, total_cnt in pref_rows:
                cursor.execute("""
                    SELECT s.name, SUM(COALESCE(vs.quantity, 1))
                    FROM visit_service vs
                    JOIN visit v ON vs.visit_id = v.id
                    JOIN service s ON vs.service_id = s.id
                    WHERE v.customer_id = ? AND s.category_id = ?
                    GROUP BY s.id
                    ORDER BY SUM(COALESCE(vs.quantity, 1)) DESC, s.name ASC
                """, (c_id, cat_id))
                detail_rows = cursor.fetchall()
                details = [{"service": r[0], "count": r[1]} for r in detail_rows]

                preferences.append({
                    "category": cat_name,
                    "count": total_cnt,
                    "details": details
                })

            return {
                "total_visits": visit_count,
                "total_amount": total_amt,
                "avg_amount": avg_amt,
                "total_duration": total_dur,
                "avg_duration": avg_dur,
                "preferences": preferences
            }
        except Exception as e:
            print(f"[DB Error] get_customer_stats: {e}")
            return {
                "total_visits": 0, "total_amount": 0, "avg_amount": 0,
                "total_duration": 0, "avg_duration": 0, "preferences": []
            }
        finally:
            conn.close()

    def get_customers_csv_data(self):
        """고객 정보, 선결제 잔액, 포인트 및 동의 내역 CSV 내보내기용 데이터 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    c.id AS 고객번호,
                    c.name AS 고객명,
                    c.phone AS 전화번호,
                    COALESCE(c.prepaid_balance, 0) AS 선결제잔액,
                    c.point AS 보유포인트,
                    CASE WHEN c.is_consent = 1 THEN '동의' ELSE '미동의' END AS 필수동의여부,
                    COALESCE(strftime('%Y-%m-%d %H:%M:%S', c.consent_at), '-') AS 필수동의일시,
                    CASE WHEN c.is_marketing_consent = 1 THEN '동의' ELSE '미동의' END AS 마케팅동의여부,
                    COALESCE(strftime('%Y-%m-%d %H:%M:%S', c.marketing_consent_at), '-') AS 마케팅동의일시,
                    c.memo AS 특이사항메모,
                    strftime('%Y-%m-%d %H:%M:%S', c.created_at) AS 최초등록일시
                FROM customer c
                WHERE c.is_active = 1
                ORDER BY c.id ASC
            """)
            return cursor.fetchall()
        except Exception as e:
            print(f"[DB Error] get_customers_csv_data: {e}")
            return []
        finally:
            conn.close()