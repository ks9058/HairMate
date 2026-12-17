#실행 명령어: python -m unittest tests/test_db_manager.py -v
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

# 프로젝트 루트 경로 추가 (직접 실행 및 unittest 모듈 실행 모두 지원)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.db_manager import DBManager


class TestDBManager(unittest.TestCase):
    """DBManager 핵심 기능 및 QA 시나리오 통합 테스트 (정상값 + 경계값)"""

    def setUp(self):
        """각 테스트마다 독립된 임시 SQLite DB 생성"""
        self._prev_db_path = os.environ.get("DB_PATH")
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db_path = tmp.name
        tmp.close()

        os.environ["DB_PATH"] = self.temp_db_path
        self.db = DBManager(db_path=self.temp_db_path)

    def tearDown(self):
        """테스트 종료 후 임시 DB 파일 및 환경변수 정리"""
        if self._prev_db_path is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._prev_db_path

        if os.path.exists(self.temp_db_path):
            try:
                os.remove(self.temp_db_path)
            except OSError:
                pass

    # =========================================================================
    # 1. DB 초기화 및 설정(Settings) 테스트
    # =========================================================================
    def test_init_db_schema_and_defaults(self):
        """[정상/경계] 11개 테이블 생성, 기본 설정값 및 init_db 중복 호출 멱등성 검증"""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {row[0] for row in cursor.fetchall()}

        expected_tables = {
            "customer", "user", "category", "service",
            "visit", "visit_service", "payment",
            "point_history", "prepaid_history", "settings", "reservation"
        }
        self.assertTrue(expected_tables.issubset(tables))

        # 기본 포인트 적립률 및 SMS 기본 설정 확인
        self.assertEqual(self.db.get_setting("point_rate_general"), "10")
        self.assertEqual(self.db.get_setting("point_rate_prepaid"), "20")
        self.assertEqual(self.db.get_setting("sms_enabled"), "1")

        # 존재하지 않는 키 조회 시 default 반환 (경계값)
        self.assertEqual(self.db.get_setting("unknown_key", default="기본값"), "기본값")

        # 설정 저장 및 덮어쓰기(UPSERT)
        self.assertTrue(self.db.set_setting("last_backup_date", "2026-12-16"))
        self.assertEqual(self.db.get_setting("last_backup_date"), "2026-12-16")
        self.assertTrue(self.db.set_setting("last_backup_date", "2026-12-17"))
        self.assertEqual(self.db.get_setting("last_backup_date"), "2026-12-17")

        # init_db() 재호출 시 '선결제' 카테고리가 중복 생성되지 않는지 확인
        self.db.init_db()
        cats, _ = self.db.fetch_active_categories_and_services()
        prepaid_cats = [c for c in cats if c["name"] == "선결제"]
        self.assertEqual(len(prepaid_cats), 1)
        self.assertEqual(prepaid_cats[0]["is_system"], 1)

    # =========================================================================
    # 2. 고객(Customer) CRUD 및 개인정보 익명화 테스트
    # =========================================================================
    def test_customer_crud_and_boundary_cases(self):
        """[정상/경계] 고객 등록, 중복 전화번호 차단, 수정, 동의 변경, 삭제 익명화 및 재등록"""
        ok, msg = self.db.add_customer("김지민", "010-1234-5678", "두피 민감", is_consent=1, is_marketing_consent=1)
        self.assertTrue(ok)
        self.assertEqual(msg, "")

        # 경계값: 동일 전화번호 중복 등록 차단
        ok_dup, msg_dup = self.db.add_customer("박서준", "010-1234-5678")
        self.assertFalse(ok_dup)
        self.assertIn("이미 등록된", msg_dup)

        ok2, _ = self.db.add_customer("이수진", "010-9876-5432", "", is_consent=1, is_marketing_consent=0)
        self.assertTrue(ok2)

        customers = self.db.get_all_customers()
        self.assertEqual(len(customers), 2)
        c1 = next(c for c in customers if c["name"] == "김지민")
        c2 = next(c for c in customers if c["name"] == "이수진")
        self.assertEqual(c1["prepaid_balance"], 0)

        # 선결제 상태 조회 (정상 / 존재하지 않는 고객)
        is_act, bal = self.db.get_customer_prepaid_status(c1["id"])
        self.assertTrue(is_act)
        self.assertEqual(bal, 0)
        self.assertEqual(self.db.get_customer_prepaid_status(999999), (False, 0))

        # 경계값: 본인 전화번호 유지하며 메모/이름만 수정 시 허용
        ok_upd1, _ = self.db.update_customer(c1["id"], "김지민(수정)", "010-1234-5678", "염색 선호")
        self.assertTrue(ok_upd1)

        # 경계값: 타인 전화번호로 수정 시 차단
        ok_upd2, msg_upd2 = self.db.update_customer(c1["id"], "김지민(수정)", "010-9876-5432", "염색 선호")
        self.assertFalse(ok_upd2)
        self.assertIn("이미 다른 고객", msg_upd2)

        # 경계값: 유효하지 않은 고객 ID 입력 방어
        ok_invalid, _ = self.db.update_customer("invalid_id", "테스트", "010-0000-1111", "")
        self.assertFalse(ok_invalid)
        self.assertFalse(self.db.delete_customer("invalid_id"))

        # 동의 상태 업데이트 및 검색 조회
        self.assertTrue(self.db.update_customer_consent(c2["id"], is_consent=1, is_marketing_consent=1))
        consented = self.db.get_consented_customers(query="이수진")
        self.assertEqual(len(consented), 1)
        self.assertEqual(consented[0]["is_marketing_consent"], 1)

        # 고객 삭제 시 개인식별정보 익명화 및 활성 목록 제외 검증
        self.assertTrue(self.db.delete_customer(c1["id"]))
        self.assertEqual(len(self.db.get_all_customers()), 1)
        self.assertEqual(self.db.get_customer_prepaid_status(c1["id"]), (False, 0))

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT name, phone, memo, point, prepaid_balance, is_active FROM customer WHERE id = ?",
                (c1["id"],)
            )
            row = cursor.fetchone()
            self.assertEqual(row[0], "(삭제된 고객)")
            self.assertEqual(row[1], f"000-0000-{c1['id']:04d}")
            self.assertEqual(row[2], "")
            self.assertEqual(row[3], 0)
            self.assertEqual(row[4], 0)
            self.assertEqual(row[5], 0)

        # 경계값: 삭제된 고객과 동일한 전화번호로 신규 고객 재등록 허용 확인
        ok_re, _ = self.db.add_customer("신규김지민", "010-1234-5678")
        self.assertTrue(ok_re)

    # =========================================================================
    # 3. 카테고리 및 시술 메뉴 관리 테스트
    # =========================================================================
    def test_categories_and_services_save_and_system_protection(self):
        """[정상/경계] 카테고리/시술 추가·삭제 저장 및 시스템 카테고리('선결제') 삭제 방어"""
        cats, svcs = self.db.fetch_active_categories_and_services()

        cats.append({"id": None, "name": "커트", "is_system": 0, "edited": False, "deleted": False})
        svcs["커트"] = [
            {"id": None, "name": "여성 커트", "price": 25000, "edited": False, "deleted": False},
            {"id": None, "name": "남성 커트", "price": 20000, "edited": False, "deleted": False},
        ]

        # 경계값: 시스템 카테고리 '선결제' 삭제 시도
        for c in cats:
            if c["name"] == "선결제":
                c["deleted"] = True

        ok, _ = self.db.save_all_changes(cats, svcs)
        self.assertTrue(ok)

        loaded_cats, loaded_svcs = self.db.fetch_active_categories_and_services()
        cat_names = [c["name"] for c in loaded_cats]
        self.assertIn("선결제", cat_names)
        self.assertIn("커트", cat_names)
        self.assertEqual(len(loaded_svcs["커트"]), 2)

        # 예약 모달용 활성 시술 조회 시 '선결제'는 제외되어야 함
        active_for_res = self.db.get_active_services_with_duration()
        self.assertTrue(all(s["category_name"] != "선결제" for s in active_for_res))
        self.assertEqual(len(active_for_res), 2)

        # 일반 카테고리 삭제 시 하위 시술까지 비활성화 확인
        for c in loaded_cats:
            if c["name"] == "커트":
                c["deleted"] = True
        ok_del, _ = self.db.save_all_changes(loaded_cats, loaded_svcs)
        self.assertTrue(ok_del)

        after_cats, after_svcs = self.db.fetch_active_categories_and_services()
        self.assertNotIn("커트", [c["name"] for c in after_cats])
        self.assertNotIn("커트", after_svcs)

    # =========================================================================
    # 4. 디자이너(User) 관리 테스트
    # =========================================================================
    def test_designer_crud_and_soft_delete(self):
        """[정상/경계] 디자이너 등록·수정·퇴사(소프트 삭제) 처리 검증"""
        ok, _ = self.db.add_designer("정원장", "010-1111-2222", "원장")
        self.assertTrue(ok)

        designers = self.db.get_all_designers()
        self.assertEqual(len(designers), 1)
        d_id = designers[0]["id"]

        self.assertTrue(self.db.update_designer(d_id, "정대표", "010-1111-3333", "대표원장")[0])
        updated = self.db.get_all_designers()[0]
        self.assertEqual(updated["name"], "정대표")

        self.assertTrue(self.db.delete_designer(d_id))
        self.assertEqual(len(self.db.get_all_designers()), 0)

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name, phone, position, is_active FROM user WHERE id = ?", (d_id,))
            row = cursor.fetchone()
            self.assertEqual(row, ("정대표", "", "퇴사", 0))

        self.assertFalse(self.db.delete_designer("not_an_int"))

    # =========================================================================
    # 5. 공통 Fixture
    # =========================================================================
    def _prepare_sale_fixtures(self):
        """결제/예약/통계 테스트용 고객, 디자이너, 일반 시술 및 선결제 상품 사전 생성"""
        self.db.add_customer("홍길동", "010-5555-6666", "초기메모")
        customer = self.db.get_all_customers()[0]

        self.db.add_designer("한디자이너", "010-7777-8888", "실장")
        designer = self.db.get_all_designers()[0]

        cats, svcs = self.db.fetch_active_categories_and_services()
        cats.append({"id": None, "name": "펌", "is_system": 0, "edited": False, "deleted": False})
        svcs["펌"] = [
            {"id": None, "name": "셋팅펌", "price": 100000, "edited": False, "deleted": False},
            {"id": None, "name": "클리닉", "price": 50000, "edited": False, "deleted": False},
        ]
        self.db.save_all_changes(cats, svcs)
        _, saved_svcs = self.db.fetch_active_categories_and_services()
        return customer, designer, saved_svcs["펌"]

    # =========================================================================
    # 6. 예약(Reservation) CRUD, 중복 시간 검증, 고객 연동 테스트
    # =========================================================================
    def test_reservation_crud_conflict_and_customer_link(self):
        """[정상/경계] 예약 등록·수정·중복 검증·취소/노쇼 제외·미등록 고객 연동·삭제"""
        customer, designer, services = self._prepare_sale_fixtures()
        date_str = datetime.now().strftime("%Y-%m-%d")
        res_time_1 = f"{date_str} 14:00:00"
        svc_ids_json = json.dumps([services[0]["id"]])

        # 1. 등록 고객 예약 생성 (14:00 ~ 15:00)
        ok_add, _ = self.db.add_reservation(
            customer_id=customer["id"],
            guest_name="이건무시되어야함",
            guest_phone="010-9999-9999",
            user_id=designer["id"],
            service_summary="셋팅펌",
            service_ids_json=svc_ids_json,
            reserved_at_str=res_time_1,
            duration_minutes=60,
            status="예약완료",
            memo="창가 자리"
        )
        self.assertTrue(ok_add)

        res_list = self.db.get_reservations(date_str, date_str, designer_id=str(designer["id"]))
        self.assertEqual(len(res_list), 1)
        r1 = res_list[0]
        self.assertFalse(r1["is_guest"])
        self.assertEqual(r1["customer_name"], "홍길동")

        # 2. 경계값: 겹치는 시간대(14:30 ~ 15:30) 중복 체크 시 차단
        is_conflict, conflict_msg = self.db.check_reservation_conflict(
            user_id=designer["id"],
            reserved_at_str=f"{date_str} 14:30:00",
            duration_minutes=60
        )
        self.assertTrue(is_conflict)
        self.assertIn("홍길동", conflict_msg)

        # 3. 경계값: 정확히 끝나는 시각(15:00 ~ 16:00)은 중복 아님
        is_conflict_edge, _ = self.db.check_reservation_conflict(
            user_id=designer["id"],
            reserved_at_str=f"{date_str} 15:00:00",
            duration_minutes=60
        )
        self.assertFalse(is_conflict_edge)

        # 4. 경계값: 본인 예약 수정 시 exclude_id로 중복 회피
        is_conflict_self, _ = self.db.check_reservation_conflict(
            user_id=designer["id"],
            reserved_at_str=res_time_1,
            duration_minutes=60,
            exclude_id=r1["id"]
        )
        self.assertFalse(is_conflict_self)

        # 5. 예약 취소 시 동일 시간대 중복 허용
        self.assertTrue(self.db.update_reservation_status(r1["id"], "취소"))
        is_conflict_after_cancel, _ = self.db.check_reservation_conflict(
            user_id=designer["id"],
            reserved_at_str=res_time_1,
            duration_minutes=60
        )
        self.assertFalse(is_conflict_after_cancel)

        # 6. 미등록 고객 예약 등록 후 정식 고객 연동
        ok_guest, _ = self.db.add_reservation(
            customer_id=None,
            guest_name="신규방문자",
            guest_phone="010-2222-3333",
            user_id=designer["id"],
            service_summary="클리닉",
            service_ids_json=json.dumps([services[1]["id"]]),
            reserved_at_str=f"{date_str} 16:00:00",
            duration_minutes=30,
            status="예약완료",
            memo="첫 방문"
        )
        self.assertTrue(ok_guest)
        guest_res = next(r for r in self.db.get_reservations(date_str, date_str) if r["is_guest"])
        self.assertEqual(guest_res["customer_name"], "신규방문자")

        self.assertTrue(self.db.link_reservation_to_customer(guest_res["id"], customer["id"]))
        linked_res = next(r for r in self.db.get_reservations(date_str, date_str) if r["id"] == guest_res["id"])
        self.assertFalse(linked_res["is_guest"])
        self.assertEqual(linked_res["customer_name"], "홍길동")

        # 7. 예약 삭제
        self.assertTrue(self.db.delete_reservation(r1["id"]))
        self.assertEqual(len(self.db.get_reservations(date_str, date_str)), 1)

    # =========================================================================
    # 7. 복합 결제(선결제 + 포인트 + 카드), 0원 결제 및 취소 원복 정합성
    # =========================================================================
    def test_complex_prepaid_point_card_and_cancel_rollback(self):
        """[정상/경계] 선결제 충전 -> 선결제+포인트+카드 복합 결제 -> 취소 시 잔액 1원/1P 오차 없이 원복"""
        customer, designer, services = self._prepare_sale_fixtures()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 1. 선결제 충전 (결제 100,000원 / 적립 120,000원 / 포인트 적립 0P)
        self.assertTrue(self.db.record_sale(
            customer_id=customer["id"],
            user_id=designer["id"],
            duration_minutes=0,
            total_amount=100000,
            used_point=0,
            earned_point=0,
            visited_at_str=now_str,
            memo="선결제 10만원권",
            cart_items=[],
            payments_history=[{"amount": 100000, "method": "카드"}],
            used_prepaid=0,
            charged_prepaid=120000,
        ))
        c1 = self.db.get_all_customers()[0]
        self.assertEqual(c1["prepaid_balance"], 120000)
        self.assertEqual(c1["point"], 0)

        # 2. 일반 시술 100,000원 결제 -> 적립 10,000P
        self.assertTrue(self.db.record_sale(
            customer_id=customer["id"],
            user_id=designer["id"],
            duration_minutes=90,
            total_amount=100000,
            used_point=0,
            earned_point=10000,
            visited_at_str=now_str,
            memo="포인트 적립용",
            cart_items=[{"id": services[0]["id"], "price": 100000, "qty": 1}],
            payments_history=[{"amount": 100000, "method": "카드"}],
        ))
        c2 = self.db.get_all_customers()[0]
        self.assertEqual(c2["point"], 10000)

        # 3. 복합 결제: 100,000원 (선결제 30,000 + 포인트 5,000 + 카드 65,000, 적립 9,500P)
        self.assertTrue(self.db.record_sale(
            customer_id=customer["id"],
            user_id=designer["id"],
            duration_minutes=90,
            total_amount=100000,
            used_point=5000,
            earned_point=9500,
            visited_at_str=now_str,
            memo="복합 결제",
            cart_items=[{"id": services[0]["id"], "price": 100000, "qty": 1}],
            payments_history=[
                {"amount": 30000, "method": "선결제"},
                {"amount": 5000, "method": "포인트"},
                {"amount": 65000, "method": "카드"},
            ],
            used_prepaid=30000,
            charged_prepaid=0,
        ))
        c3 = self.db.get_all_customers()[0]
        self.assertEqual(c3["prepaid_balance"], 90000)  # 120,000 - 30,000
        self.assertEqual(c3["point"], 14500)            # 10,000 - 5,000 + 9,500

        # 4. 복합 결제 취소 -> 정확히 2차 결제 직후 상태(선결제 120,000 / 포인트 10,000)로 원복
        latest_sale = self.db.get_sales_cancel_list(query="홍길동")[0]
        ok_cancel, _ = self.db.cancel_sale_transaction(latest_sale["visit_id"])
        self.assertTrue(ok_cancel)

        c4 = self.db.get_all_customers()[0]
        self.assertEqual(c4["prepaid_balance"], 120000)
        self.assertEqual(c4["point"], 10000)

    def test_record_sale_and_cancel_transaction_with_point_guard(self):
        """[정상/경계] 결제 취소 시 포인트 음수 방지(MAX(0, ...)) 및 툴팁 포맷 검증"""
        customer, designer, services = self._prepare_sale_fixtures()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 1차: 150,000원 -> 15,000P 적립
        self.db.record_sale(
            customer_id=customer["id"], user_id=designer["id"], duration_minutes=120,
            total_amount=150000, used_point=0, earned_point=15000,
            visited_at_str=now_str, memo="1차",
            cart_items=[{"id": services[0]["id"], "price": 100000, "qty": 1}, {"id": services[1]["id"], "price": 50000, "qty": 1}],
            payments_history=[{"amount": 100000, "method": "카드"}, {"amount": 50000, "method": "현금"}]
        )
        # 2차: 15,000P 전액 사용 (보유 0P)
        self.db.record_sale(
            customer_id=customer["id"], user_id=designer["id"], duration_minutes=60,
            total_amount=50000, used_point=15000, earned_point=0,
            visited_at_str=now_str, memo="2차",
            cart_items=[{"id": services[1]["id"], "price": 50000, "qty": 1}],
            payments_history=[{"amount": 35000, "method": "카드"}, {"amount": 15000, "method": "포인트"}]
        )

        cancel_list = self.db.get_sales_cancel_list(query="홍길동")
        sale_2, sale_1 = cancel_list[0], cancel_list[1]

        self.assertEqual(sale_1["services_list"], ["셋팅펌", "클리닉"])
        self.assertEqual(sale_1["payment_methods_list"], ["카드 : 100,000원", "현금 : 50,000원"])
        self.assertEqual(sale_2["payment_methods_list"], ["카드 : 35,000원", "포인트 : 15,000P"])

        # 잔액 0P 상태에서 15,000P 적립됐던 1차 취소 -> 음수 방지(0P 유지)
        self.assertTrue(self.db.cancel_sale_transaction(sale_1["visit_id"])[0])
        self.assertEqual(self.db.get_all_customers()[0]["point"], 0)

        # 2차 취소 -> 사용 포인트 15,000P 원복
        self.assertTrue(self.db.cancel_sale_transaction(sale_2["visit_id"])[0])
        self.assertEqual(self.db.get_all_customers()[0]["point"], 15000)

        # 존재하지 않는 visit_id 취소 방어
        ok_none, msg_none = self.db.cancel_sale_transaction(999999)
        self.assertFalse(ok_none)
        self.assertIn("존재하지 않는", msg_none)

    def test_record_sale_rollback_on_invalid_customer(self):
        """[경계] 존재하지 않는 고객 ID로 결제 시 트랜잭션 롤백 보장 검증"""
        _, designer, services = self._prepare_sale_fixtures()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        ok = self.db.record_sale(
            customer_id=999999, user_id=designer["id"], duration_minutes=30,
            total_amount=50000, used_point=0, earned_point=5000,
            visited_at_str=now_str, memo="",
            cart_items=[{"id": services[1]["id"], "price": 50000, "qty": 1}],
            payments_history=[{"amount": 50000, "method": "카드"}]
        )
        self.assertFalse(ok)
        self.assertEqual(len(self.db.get_sales_cancel_list()), 0)

    # =========================================================================
    # 8. 월간 캘린더 vs 기간별 상세 분석 실매출/총매출 교차 검증
    # =========================================================================
    def test_monthly_calendar_and_period_analytics_cross_check(self):
        """[QA] 총매출/실매출(선결제·포인트 사용 제외) 캘린더와 상세 분석 집계 수치 1원 단위 교차 검증"""
        customer, designer, services = self._prepare_sale_fixtures()
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        now_dt_str = now.strftime("%Y-%m-%d %H:%M:%S")

        # 1. 카드 100,000원 일반 시술 (총매출 +100,000 / 실매출 +100,000)
        self.db.record_sale(
            customer["id"], designer["id"], 90, 100000, 0, 10000, now_dt_str, "",
            [{"id": services[0]["id"], "price": 100000, "qty": 1}],
            [{"amount": 100000, "method": "카드"}]
        )
        # 2. 선결제 50,000원 충전 (총매출 +50,000 / 실매출 +50,000)
        self.db.record_sale(
            customer["id"], designer["id"], 0, 50000, 0, 0, now_dt_str, "",
            [], [{"amount": 50000, "method": "현금"}], used_prepaid=0, charged_prepaid=60000
        )
        # 3. 선결제 30,000원 + 카드 20,000원 (총매출 +50,000 / 실매출 +20,000)
        self.db.record_sale(
            customer["id"], designer["id"], 30, 50000, 0, 5000, now_dt_str, "",
            [{"id": services[1]["id"], "price": 50000, "qty": 1}],
            [{"amount": 30000, "method": "선결제"}, {"amount": 20000, "method": "카드"}],
            used_prepaid=30000, charged_prepaid=0
        )
        # 4. 포인트 10,000P 전액 결제(0원 결제) (총매출 +10,000 / 실매출 +0)
        self.db.record_sale(
            customer["id"], designer["id"], 10, 10000, 10000, 0, now_dt_str, "",
            [{"id": services[1]["id"], "price": 10000, "qty": 1}],
            [{"amount": 10000, "method": "포인트"}]
        )

        # 예상 합계: 총매출 210,000 / 실매출 170,000
        cal_data = self.db.get_monthly_sales_calendar(now.year, now.month, designer_id=str(designer["id"]))
        period_data = self.db.get_period_sales_analysis(today_str, today_str, designer_id=str(designer["id"]))

        self.assertEqual(cal_data["monthly_total_sales"], 210000)
        self.assertEqual(cal_data["monthly_total_net_sales"], 170000)
        self.assertEqual(cal_data["monthly_total_payments"], 4)

        # 캘린더 ↔ 상세 분석 교차 검증
        self.assertEqual(cal_data["monthly_total_sales"], period_data["total_sales"])
        self.assertEqual(cal_data["monthly_total_net_sales"], period_data["net_sales"])
        self.assertEqual(period_data["payments"]["카드"], 120000)
        self.assertEqual(period_data["payments"]["현금"], 50000)
        self.assertEqual(period_data["payments"]["선결제"], 30000)
        self.assertEqual(period_data["payments"]["포인트"], 10000)

        # 빈 날짜/디자이너 경계값
        yesterday_str = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        empty_period = self.db.get_period_sales_analysis(yesterday_str, yesterday_str, designer_id="all")
        self.assertEqual(empty_period["total_sales"], 0)
        self.assertEqual(empty_period["net_sales"], 0)

    def test_sales_analytics_empty_and_csv(self):
        """[정상/경계] 빈 DB ZeroDivision 방어 및 CSV 내보내기 데이터 검증"""
        empty_daily = self.db.get_daily_sales_analysis()
        self.assertEqual(empty_daily["today_sales"], 0)
        self.assertEqual(empty_daily["today_customer_spend"], 0)
        self.assertEqual(empty_daily["today_payments"]["card_share"], 0.0)

        customer, designer, services = self._prepare_sale_fixtures()
        now_dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.db.record_sale(
            customer["id"], designer["id"], 90, 100000, 0, 10000, now_dt_str, "통계테스트",
            [{"id": services[0]["id"], "price": 100000, "qty": 1}],
            [{"amount": 100000, "method": "카드"}]
        )

        cust_csv = self.db.get_customers_csv_data()
        sales_csv = self.db.get_sales_csv_data()
        self.assertEqual(len(cust_csv), 1)
        self.assertEqual(len(sales_csv), 1)
        self.assertEqual(sales_csv[0][1], "홍길동")


if __name__ == "__main__":
    unittest.main(verbosity=2)