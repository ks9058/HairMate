import inspect
import os
import tempfile
from core.db_manager import DBManager


EXPECTED_METHODS = {
    # BaseDB
    "__init__", "get_connection", "transaction", "init_db",
    # SettingDBMixin
    "get_setting", "set_setting",
    "fetch_active_categories_and_services", "save_all_changes",
    "get_all_designers", "add_designer", "update_designer", "delete_designer",
    # CustomerDBMixin
    "get_all_customers", "get_customer_prepaid_status", "get_consented_customers",
    "check_phone_duplicate", "add_customer", "update_customer",
    "update_customer_consent", "delete_customer",
    "get_customer_visit_history", "get_customer_stats", "get_customers_csv_data",
    # PaymentDBMixin
    "record_sale", "get_sales_cancel_list", "cancel_sale_transaction",
    # AnalyticsDBMixin
    "get_monthly_sales_calendar", "get_daily_sales_analysis",
    "get_period_sales_analysis", "get_sales_csv_data",
    # ReservationDBMixin
    "get_active_services_with_duration", "get_reservations",
    "check_reservation_conflict", "add_reservation", "update_reservation",
    "link_reservation_to_customer", "update_reservation_status", "delete_reservation",
}


def run_verification():
    # 1. 메서드 누락 검사
    actual_methods = {
        name for name, member in inspect.getmembers(DBManager, predicate=inspect.isfunction)
    }
    missing = EXPECTED_METHODS - actual_methods
    assert not missing, f"누락된 메서드 발견: {missing}"
    print(f"[PASS] 메서드 검증 완료 ({len(EXPECTED_METHODS)}개 모두 존재)")

    # 2. 임시 DB로 전체 도메인 CRUD + 트랜잭션 통합 검증
    fd, tmp_db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        db = DBManager(db_path=tmp_db_path)

        # 설정 & 디자이너 & 시술 추가
        assert db.set_setting("point_rate_general", "15")
        assert db.get_setting("point_rate_general") == "15"
        ok, _ = db.add_designer("김디자이너", "010-1111-2222", "원장")
        assert ok
        designer_id = db.get_all_designers()[0]["id"]

        cats, svcs = db.fetch_active_categories_and_services()
        cats.append({"name": "커트", "edited": True, "deleted": False})
        svcs["커트"] = [{"name": "여성커트", "price": 20000, "duration_minutes": 40, "edited": True, "deleted": False}]
        ok, _ = db.save_all_changes(cats, svcs)
        assert ok
        _, saved_svcs = db.fetch_active_categories_and_services()
        cut_svc = saved_svcs["커트"][0]

        # 고객 등록
        ok, _ = db.add_customer("홍길동", "010-9999-8888", "테스트 메모", 1, 1)
        assert ok
        cust_id = db.get_all_customers()[0]["id"]

        # 예약 등록 및 중복 검증
        ok, _ = db.add_reservation(
            cust_id, "", "", designer_id, "여성커트", f"[{cut_svc['id']}]",
            "2026-12-16 14:00", 40, "예약완료", ""
        )
        assert ok
        conflict, _ = db.check_reservation_conflict(designer_id, "2026-12-16 14:20", 30)
        assert conflict, "예약 시간 중복 감지 실패"

        # 결제 등록 및 분석/취소 검증
        ok = db.record_sale(
            customer_id=cust_id, user_id=designer_id, duration_minutes=40,
            total_amount=20000, used_point=0, earned_point=3000,
            visited_at_str="2026-12-16 15:00:00", memo="방문완료",
            cart_items=[{"id": cut_svc["id"], "price": 20000, "qty": 1}],
            payments_history=[{"amount": 20000, "method": "카드"}]
        )
        assert ok
        assert db.get_all_customers()[0]["point"] == 3000

        cal_data = db.get_monthly_sales_calendar(2026, 12)
        assert cal_data["monthly_total_sales"] == 20000
        daily_data = db.get_daily_sales_analysis()
        assert "today_sales" in daily_data
        period_data = db.get_period_sales_analysis("2026-12-01", "2026-12-31")
        assert period_data["total_sales"] == 20000

        cancel_list = db.get_sales_cancel_list()
        assert len(cancel_list) == 1
        ok, _ = db.cancel_sale_transaction(cancel_list[0]["visit_id"])
        assert ok
        assert db.get_all_customers()[0]["point"] == 0

        print("[PASS] 전 도메인(설정/고객/예약/결제/매출분석/결제취소) CRUD 및 트랜잭션 무결성 검증 완료")
    finally:
        if os.path.exists(tmp_db_path):
            os.remove(tmp_db_path)


if __name__ == "__main__":
    run_verification()