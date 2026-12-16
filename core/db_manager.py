from core.base_db import BaseDB
from core.setting_db import SettingDBMixin
from core.customer_db import CustomerDBMixin
from core.payment_db import PaymentDBMixin
from core.analytics_db import AnalyticsDBMixin
from core.reservation_db import ReservationDBMixin


class DBManager(
    BaseDB,
    SettingDBMixin,
    CustomerDBMixin,
    PaymentDBMixin,
    AnalyticsDBMixin,
    ReservationDBMixin,
):
    """11개 테이블 스키마 생성/마이그레이션 전담 및 도메인별 CRUD 통합 클래스"""

    def __init__(self, db_path: str | None = None):
        super().__init__(db_path=db_path)
        self.init_db()

    def init_db(self):
        """최신 11개 테이블 스키마 생성 및 기존 DB 호환 자동 마이그레이션 수행"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()

            # 1. 고객 (customer)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS customer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL UNIQUE,
                point INTEGER NOT NULL DEFAULT 0,
                prepaid_balance INTEGER NOT NULL DEFAULT 0,
                memo TEXT DEFAULT '',
                is_consent INTEGER NOT NULL DEFAULT 0,
                consent_at DATETIME,
                is_marketing_consent INTEGER NOT NULL DEFAULT 0,
                marketing_consent_at DATETIME,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime'))
            );
            """)

            # 2. 사용자/직원/디자이너 (user)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS user (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                position TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime'))
            );
            """)

            # 3. 카테고리 (category)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS category (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                display_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                is_system INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime'))
            );
            """)

            cursor.execute("PRAGMA table_info(category);")
            cat_cols = [col[1] for col in cursor.fetchall()]
            if "is_system" not in cat_cols:
                cursor.execute("ALTER TABLE category ADD COLUMN is_system INTEGER NOT NULL DEFAULT 0;")

            cursor.execute("SELECT COUNT(*) FROM category WHERE name = '선결제';")
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "INSERT INTO category (name, display_order, is_active, is_system) VALUES ('선결제', 0, 1, 1);"
                )
            else:
                cursor.execute("UPDATE category SET is_system = 1 WHERE name = '선결제';")

            # 4. 시술 (service)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS service (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                price INTEGER NOT NULL DEFAULT 0,
                duration_minutes INTEGER DEFAULT 30,
                prepaid_charge_amount INTEGER NOT NULL DEFAULT 0,
                display_order INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (category_id) REFERENCES category(id) ON DELETE RESTRICT
            );
            """)

            cursor.execute("PRAGMA table_info(service);")
            svc_cols = [col[1] for col in cursor.fetchall()]
            if "duration_minutes" not in svc_cols:
                cursor.execute("ALTER TABLE service ADD COLUMN duration_minutes INTEGER DEFAULT 30;")
            if "prepaid_charge_amount" not in svc_cols:
                cursor.execute("ALTER TABLE service ADD COLUMN prepaid_charge_amount INTEGER NOT NULL DEFAULT 0;")
                cursor.execute("""
                    UPDATE service
                    SET prepaid_charge_amount = CAST(ROUND(price * (1.0 + COALESCE(
                        (SELECT CAST(value AS REAL) / 100.0 FROM settings WHERE key = 'point_rate_prepaid'),
                        0.20
                    ))) AS INTEGER)
                    WHERE category_id IN (SELECT id FROM category WHERE name = '선결제')
                      AND prepaid_charge_amount = 0;
                """)

            # 5. 방문 및 결제 건 (visit)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS visit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                user_id INTEGER,
                total_duration_minutes INTEGER DEFAULT 0,
                original_amount INTEGER NOT NULL DEFAULT 0,
                discount_amount INTEGER NOT NULL DEFAULT 0,
                used_point INTEGER NOT NULL DEFAULT 0,
                used_prepaid INTEGER NOT NULL DEFAULT 0,
                total_amount INTEGER NOT NULL DEFAULT 0,
                visited_at DATETIME DEFAULT (datetime('now', 'localtime')),
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (customer_id) REFERENCES customer(id) ON DELETE RESTRICT,
                FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE SET NULL
            );
            """)

            # 6. 상세 시술 내역 (visit_service)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS visit_service (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visit_id INTEGER NOT NULL,
                service_id INTEGER NOT NULL,
                user_id INTEGER,
                price INTEGER NOT NULL DEFAULT 0,
                quantity INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (visit_id) REFERENCES visit(id) ON DELETE CASCADE,
                FOREIGN KEY (service_id) REFERENCES service(id) ON DELETE RESTRICT,
                FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE SET NULL
            );
            """)

            # 7. 결제 수단별 기록 (payment)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS payment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visit_id INTEGER NOT NULL,
                amount INTEGER NOT NULL DEFAULT 0,
                payment_method TEXT NOT NULL,
                paid_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (visit_id) REFERENCES visit(id) ON DELETE CASCADE
            );
            """)

            # 8. 일반 포인트 이력 (point_history)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS point_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                visit_id INTEGER,
                amount INTEGER NOT NULL,
                type TEXT NOT NULL,
                description TEXT,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (customer_id) REFERENCES customer(id) ON DELETE RESTRICT,
                FOREIGN KEY (visit_id) REFERENCES visit(id) ON DELETE SET NULL
            );
            """)

            # 9. 선결제 이력 (prepaid_history)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS prepaid_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                visit_id INTEGER,
                amount INTEGER NOT NULL,
                type TEXT NOT NULL,
                balance_after INTEGER NOT NULL DEFAULT 0,
                description TEXT,
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (customer_id) REFERENCES customer(id) ON DELETE RESTRICT,
                FOREIGN KEY (visit_id) REFERENCES visit(id) ON DELETE SET NULL
            );
            """)

            # 10. 설정 (settings)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE NOT NULL,
                value TEXT NOT NULL,
                updated_at DATETIME DEFAULT (datetime('now', 'localtime'))
            );
            """)

            # 11. 예약 (reservation)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS reservation (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER,
                guest_name TEXT DEFAULT '',
                guest_phone TEXT DEFAULT '',
                user_id INTEGER,
                service_summary TEXT DEFAULT '',
                service_ids_json TEXT DEFAULT '[]',
                reserved_at DATETIME NOT NULL,
                duration_minutes INTEGER NOT NULL DEFAULT 60,
                status TEXT NOT NULL DEFAULT '예약완료',
                memo TEXT DEFAULT '',
                created_at DATETIME DEFAULT (datetime('now', 'localtime')),
                updated_at DATETIME DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (customer_id) REFERENCES customer(id) ON DELETE SET NULL,
                FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE SET NULL
            );
            """)

            cursor.execute("""
                UPDATE reservation
                SET guest_name = '', guest_phone = ''
                WHERE customer_id IS NOT NULL
                  AND (COALESCE(guest_name, '') != '' OR COALESCE(guest_phone, '') != '');
            """)

            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('point_rate_general', '10');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('point_rate_prepaid', '20');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('shop_name', '');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_enabled', '1');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_api_key', '');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_api_secret', '');")
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('sms_sender_phone', '');")

            conn.commit()
        finally:
            conn.close()