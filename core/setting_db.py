class SettingDBMixin:
    """전역 설정(Settings), 시술 카테고리·상품(Category & Service), 디자이너(User) 및 CSV 데이터 내보내기 도메인 DB 헬퍼"""

    # -------------------------------------------------------------
    # Settings 헬퍼
    # -------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row[0] if row else default
        except Exception as e:
            print(f"[DB Error] get_setting: {e}")
            return default
        finally:
            conn.close()

    def set_setting(self, key: str, value: str) -> bool:
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, datetime('now', 'localtime'))
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = datetime('now', 'localtime')
            """, (key, str(value)))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] set_setting: {e}")
            return False
        finally:
            conn.close()

    # -------------------------------------------------------------
    # Category & Service 헬퍼 (시술시간 / 선결제 적립금액 포함)
    # -------------------------------------------------------------
    def fetch_active_categories_and_services(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT id, name, is_system
                FROM category
                WHERE is_active = 1
                ORDER BY display_order ASC, id ASC
            """)
            categories_rows = cursor.fetchall()

            categories_data = []
            services_map = {}

            for cat_id, cat_name, is_sys in categories_rows:
                categories_data.append({
                    "id": cat_id,
                    "name": cat_name,
                    "is_system": is_sys,
                    "edited": False,
                    "deleted": False,
                })

                cursor.execute("""
                    SELECT id, name, price, COALESCE(duration_minutes, 30), COALESCE(prepaid_charge_amount, 0)
                    FROM service
                    WHERE category_id = ? AND is_active = 1
                    ORDER BY display_order ASC, id ASC
                """, (cat_id,))
                services_rows = cursor.fetchall()

                services_map[cat_name] = [
                    {
                        "id": s_id,
                        "name": s_name,
                        "price": int(s_price or 0),
                        "duration_minutes": int(s_dur or 30),
                        "prepaid_charge_amount": int(s_prepaid or 0),
                        "edited": False,
                        "deleted": False,
                    }
                    for s_id, s_name, s_price, s_dur, s_prepaid in services_rows
                ]

            return categories_data, services_map
        finally:
            conn.close()

    def save_all_changes(self, categories_data, services_map):
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("BEGIN TRANSACTION;")

            for idx, cat in enumerate(categories_data):
                cat_id = cat.get("id")
                name = cat["name"]
                is_prepaid = (name == "선결제" or cat.get("is_system") == 1)

                if is_prepaid:
                    is_active = 1
                else:
                    is_active = 0 if cat.get("deleted", False) else 1

                display_order = idx

                if cat_id is None:
                    cursor.execute("""
                        INSERT INTO category (name, display_order, is_active, is_system)
                        VALUES (?, ?, ?, ?)
                    """, (name, display_order, is_active, 1 if is_prepaid else 0))
                    cat["id"] = cursor.lastrowid
                else:
                    cursor.execute("""
                        UPDATE category
                        SET name = ?, display_order = ?, is_active = ?, updated_at = datetime('now', 'localtime')
                        WHERE id = ?
                    """, (name, display_order, is_active, cat_id))

            for cat in categories_data:
                cat_id = cat.get("id")
                cat_name = cat["name"]
                is_prepaid = (cat_name == "선결제" or cat.get("is_system") == 1)
                services = services_map.get(cat_name, [])
                cat_deleted = cat.get("deleted", False) and not is_prepaid

                for s_idx, svc in enumerate(services):
                    svc_id = svc.get("id")
                    svc_name = svc["name"]
                    price = int(svc.get("price", 0))
                    duration_minutes = 0 if is_prepaid else int(svc.get("duration_minutes", 30))
                    prepaid_charge_amount = int(svc.get("prepaid_charge_amount", price)) if is_prepaid else 0
                    display_order = s_idx

                    is_active = 0 if (svc.get("deleted", False) or cat_deleted) else 1

                    if svc_id is None:
                        cursor.execute("""
                            INSERT INTO service (
                                category_id, name, price, duration_minutes,
                                prepaid_charge_amount, display_order, is_active
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (cat_id, svc_name, price, duration_minutes, prepaid_charge_amount, display_order, is_active))
                        svc["id"] = cursor.lastrowid
                    else:
                        cursor.execute("""
                            UPDATE service
                            SET category_id = ?,
                                name = ?,
                                price = ?,
                                duration_minutes = ?,
                                prepaid_charge_amount = ?,
                                display_order = ?,
                                is_active = ?,
                                updated_at = datetime('now', 'localtime')
                            WHERE id = ?
                        """, (cat_id, svc_name, price, duration_minutes, prepaid_charge_amount, display_order, is_active, svc_id))

            conn.commit()
            return True, "변경 사항이 성공적으로 저장되었습니다."

        except Exception as e:
            conn.rollback()
            print(f"[DB Error] save_all_changes: {e}")
            return False, f"저장 중 오류가 발생했습니다: {str(e)}"

        finally:
            conn.close()

    # -------------------------------------------------------------
    # User / Designer CRUD 헬퍼
    # -------------------------------------------------------------
    def get_all_designers(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT id, name, phone, position
                FROM user
                WHERE is_active = 1
                ORDER BY id ASC
            """)
            rows = cursor.fetchall()
            return [{"id": r[0], "name": r[1], "phone": r[2] or "", "position": r[3] or ""} for r in rows]
        except Exception as e:
            print(f"[DB Error] get_all_designers: {e}")
            return []
        finally:
            conn.close()

    def add_designer(self, name: str, phone: str, position: str) -> tuple[bool, str]:
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO user (name, phone, position, is_active)
                VALUES (?, ?, ?, 1)
            """, (name, phone, position))
            conn.commit()
            return True, ""
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] add_designer: {e}")
            return False, str(e)
        finally:
            conn.close()

    def update_designer(self, user_id: int, name: str, phone: str, position: str) -> tuple[bool, str]:
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE user
                SET name = ?, phone = ?, position = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (name, phone, position, user_id))
            conn.commit()
            return True, ""
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] update_designer: {e}")
            return False, str(e)
        finally:
            conn.close()

    def delete_designer(self, user_id: int) -> bool:
        """직원 삭제 처리 (과거 매출 통계 보존 + 개인 연락처 익명화)"""
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return False

        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE user
                SET is_active = 0,
                    phone = '',
                    position = '퇴사',
                    updated_at = datetime('now', 'localtime')
                WHERE id = ? AND is_active = 1
            """, (user_id,))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            print(f"[DB Error] delete_designer: {e}")
            return False
        finally:
            conn.close()

    # -------------------------------------------------------------
    # CSV 데이터 내보내기 헬퍼
    # -------------------------------------------------------------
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

    def get_sales_csv_data(self):
        """매출 및 시술 결제 내역 CSV 내보내기용 데이터 조회"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    v.id AS 방문번호,
                    c.name AS 고객명,
                    c.phone AS 전화번호,
                    COALESCE(u.name, '-') AS 담당디자이너,
                    v.total_amount AS 결제금액,
                    COALESCE(v.used_prepaid, 0) AS 사용선결제,
                    v.used_point AS 사용포인트,
                    v.total_duration_minutes AS 소요시간_분,
                    COALESCE((
                        SELECT GROUP_CONCAT(
                            CASE
                                WHEN COALESCE(vs.quantity, 1) > 1 THEN s.name || ' (' || vs.quantity || '개)'
                                ELSE s.name
                            END, ', ')
                        FROM visit_service vs
                        JOIN service s ON vs.service_id = s.id
                        WHERE vs.visit_id = v.id
                    ), '-') AS 시술항목,
                    COALESCE((
                        SELECT GROUP_CONCAT(DISTINCT payment_method)
                        FROM payment
                        WHERE visit_id = v.id
                    ), '-') AS 결제수단,
                    strftime('%Y-%m-%d %H:%M:%S', v.visited_at) AS 방문결제일시
                FROM visit v
                JOIN customer c ON v.customer_id = c.id
                LEFT JOIN user u ON v.user_id = u.id
                ORDER BY v.visited_at DESC, v.id DESC
            """)
            return cursor.fetchall()
        except Exception as e:
            print(f"[DB Error] get_sales_csv_data: {e}")
            return []
        finally:
            conn.close()