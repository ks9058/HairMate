import calendar
from datetime import datetime, timedelta


class AnalyticsDBMixin:
    """매출 캘린더, 금일/기간별 매출 분석 도메인 DB 헬퍼"""

    def get_monthly_sales_calendar(self, year: int, month: int, designer_id: str = "all"):
        """월간 매출 캘린더용 일별 매출액, 실매출액(선결제·포인트 사용 제외), 누적 매출액, 방문/예약/결제건 집계"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            days_in_month = calendar.monthrange(year, month)[1]
            start_date = f"{year:04d}-{month:02d}-01"
            end_date = f"{year:04d}-{month:02d}-{days_in_month:02d}"

            params = [start_date, end_date]
            designer_where = ""
            res_designer_where = ""
            if designer_id and designer_id != "all":
                designer_where = " AND v.user_id = ? "
                res_designer_where = " AND r.user_id = ? "
                params.append(int(designer_id))

            cursor.execute(f"""
                SELECT
                    strftime('%Y-%m-%d', v.visited_at) AS dt,
                    COALESCE(SUM(v.total_amount), 0) AS daily_sales,
                    COALESCE(SUM(MAX(0, v.total_amount - COALESCE(v.used_prepaid, 0) - COALESCE(v.used_point, 0))), 0) AS daily_net_sales,
                    COUNT(DISTINCT v.customer_id) AS visitor_count,
                    COUNT(v.id) AS payment_count
                FROM visit v
                WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                GROUP BY dt
                ORDER BY dt ASC
            """, params)

            raw_map = {}
            for r in cursor.fetchall():
                raw_map[r[0]] = {
                    "daily_sales": int(r[1] or 0),
                    "daily_net_sales": int(r[2] or 0),
                    "visitor_count": int(r[3] or 0),
                    "payment_count": int(r[4] or 0),
                }

            cursor.execute(f"""
                SELECT
                    strftime('%Y-%m-%d', r.reserved_at) AS dt,
                    COUNT(r.id) AS reservation_count
                FROM reservation r
                WHERE strftime('%Y-%m-%d', r.reserved_at) BETWEEN ? AND ?
                  AND r.status != '취소' {res_designer_where}
                GROUP BY dt
                ORDER BY dt ASC
            """, params)

            res_map = {}
            for r in cursor.fetchall():
                res_map[r[0]] = int(r[1] or 0)

            daily_map = {}
            cumulative_sales = 0
            cumulative_net_sales = 0
            total_visitors = 0
            total_reservations = 0
            total_payments = 0

            for day in range(1, days_in_month + 1):
                dt_str = f"{year:04d}-{month:02d}-{day:02d}"
                info = raw_map.get(dt_str, {
                    "daily_sales": 0,
                    "daily_net_sales": 0,
                    "visitor_count": 0,
                    "payment_count": 0
                })
                res_cnt = res_map.get(dt_str, 0)

                cumulative_sales += info["daily_sales"]
                cumulative_net_sales += info["daily_net_sales"]
                total_visitors += info["visitor_count"]
                total_reservations += res_cnt
                total_payments += info["payment_count"]

                daily_map[day] = {
                    "date": dt_str,
                    "daily_sales": info["daily_sales"],
                    "daily_net_sales": info["daily_net_sales"],
                    "cumulative_sales": cumulative_sales,
                    "cumulative_net_sales": cumulative_net_sales,
                    "visitor_count": info["visitor_count"],
                    "reservation_count": res_cnt,
                    "payment_count": info["payment_count"],
                }

            return {
                "year": year,
                "month": month,
                "days_in_month": days_in_month,
                "monthly_total_sales": cumulative_sales,
                "monthly_total_net_sales": cumulative_net_sales,
                "monthly_total_visitors": total_visitors,
                "monthly_total_reservations": total_reservations,
                "monthly_total_payments": total_payments,
                "daily_map": daily_map,
            }
        except Exception as e:
            print(f"[DB Error] get_monthly_sales_calendar: {e}")
            return {
                "year": year,
                "month": month,
                "days_in_month": calendar.monthrange(year, month)[1],
                "monthly_total_sales": 0,
                "monthly_total_net_sales": 0,
                "monthly_total_visitors": 0,
                "monthly_total_reservations": 0,
                "monthly_total_payments": 0,
                "daily_map": {},
            }
        finally:
            conn.close()

    def get_daily_sales_analysis(self):
        """금일 매출 분석 4종 KPI 카드, 결제 수단별 금액/비율(카드/현금/선결제/포인트), 전월 대비 매출 비교 및 TOP3 시술 집계"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT COALESCE(SUM(total_amount), 0), COUNT(id)
                FROM visit
                WHERE strftime('%Y-%m-%d', visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
            """)
            today_row = cursor.fetchone()
            today_sales = today_row[0]
            today_visitors = today_row[1]
            today_customer_spend = int(today_sales / today_visitors) if today_visitors > 0 else 0

            cursor.execute("""
                SELECT COALESCE(SUM(total_amount), 0), COUNT(id)
                FROM visit
                WHERE strftime('%Y-%m-%d', visited_at) = strftime('%Y-%m-%d', 'now', 'localtime', '-1 day')
            """)
            yesterday_row = cursor.fetchone()
            yesterday_sales = yesterday_row[0]
            yesterday_visitors = yesterday_row[1]

            cursor.execute("""
                SELECT COUNT(DISTINCT strftime('%Y-%m-%d', visited_at)),
                       COALESCE(SUM(total_amount), 0)
                FROM visit
            """)
            total_days_row = cursor.fetchone()
            active_days = total_days_row[0] or 1
            all_sales = total_days_row[1]
            avg_daily_sales = int(all_sales / active_days) if active_days > 0 else 0

            today_payments = {"카드": 0, "현금": 0, "선결제": 0, "포인트": 0}

            cursor.execute("""
                SELECT
                    p.payment_method,
                    COALESCE(SUM(p.amount), 0)
                FROM payment p
                JOIN visit v ON p.visit_id = v.id
                WHERE strftime('%Y-%m-%d', v.visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
                GROUP BY p.payment_method
            """)
            for row in cursor.fetchall():
                pm = (row[0] or "").lower()
                amt = row[1] or 0
                if "카드" in pm or "card" in pm:
                    today_payments["카드"] += amt
                elif "현금" in pm or "cash" in pm:
                    today_payments["현금"] += amt
                elif "선결제" in pm or "prepaid" in pm:
                    today_payments["선결제"] += amt
                elif "포인트" in pm or "point" in pm or "적립" in pm:
                    today_payments["포인트"] += amt
                else:
                    today_payments["카드"] += amt

            cursor.execute("""
                SELECT COALESCE(SUM(used_point), 0), COALESCE(SUM(used_prepaid), 0)
                FROM visit
                WHERE strftime('%Y-%m-%d', visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
            """)
            v_used_row = cursor.fetchone()
            v_used_point = v_used_row[0] or 0
            v_used_prepaid = v_used_row[1] or 0

            cursor.execute("""
                SELECT COALESCE(SUM(ABS(amount)), 0)
                FROM point_history ph
                JOIN visit v ON ph.visit_id = v.id
                WHERE ph.type = 'USE' AND strftime('%Y-%m-%d', v.visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
            """)
            history_used_point = cursor.fetchone()[0] or 0

            cursor.execute("""
                SELECT COALESCE(SUM(ABS(amount)), 0)
                FROM prepaid_history prh
                JOIN visit v ON prh.visit_id = v.id
                WHERE prh.type = 'USE' AND strftime('%Y-%m-%d', v.visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
            """)
            history_used_prepaid = cursor.fetchone()[0] or 0

            today_payments["포인트"] = max(today_payments["포인트"], v_used_point, history_used_point)
            today_payments["선결제"] = max(today_payments["선결제"], v_used_prepaid, history_used_prepaid)

            t_card = today_payments["카드"]
            t_cash = today_payments["현금"]
            t_prepaid = today_payments["선결제"]
            t_point = today_payments["포인트"]
            t_sum = t_card + t_cash + t_prepaid + t_point

            card_share = round((t_card / t_sum) * 100, 1) if t_sum > 0 else 0.0
            cash_share = round((t_cash / t_sum) * 100, 1) if t_sum > 0 else 0.0
            prepaid_share = round((t_prepaid / t_sum) * 100, 1) if t_sum > 0 else 0.0
            point_share = round((t_point / t_sum) * 100, 1) if t_sum > 0 else 0.0

            now = datetime.now()
            curr_year = now.year
            curr_month = now.month
            curr_day = now.day

            this_month_start = f"{curr_year:04d}-{curr_month:02d}-01"
            this_month_end = f"{curr_year:04d}-{curr_month:02d}-{curr_day:02d}"

            cursor.execute("""
                SELECT COALESCE(SUM(total_amount), 0)
                FROM visit
                WHERE strftime('%Y-%m-%d', visited_at) BETWEEN ? AND ?
            """, (this_month_start, this_month_end))
            this_month_sales = cursor.fetchone()[0]

            if curr_month == 1:
                prev_year = curr_year - 1
                prev_month = 12
            else:
                prev_year = curr_year
                prev_month = curr_month - 1

            prev_month_start = f"{prev_year:04d}-{prev_month:02d}-01"
            max_days_prev = calendar.monthrange(prev_year, prev_month)[1]
            target_prev_day = min(curr_day, max_days_prev)
            prev_month_end = f"{prev_year:04d}-{prev_month:02d}-{target_prev_day:02d}"

            cursor.execute("""
                SELECT COALESCE(SUM(total_amount), 0)
                FROM visit
                WHERE strftime('%Y-%m-%d', visited_at) BETWEEN ? AND ?
            """, (prev_month_start, prev_month_end))
            prev_month_sales = cursor.fetchone()[0]

            if prev_month_sales > 0:
                diff_percent = round(((this_month_sales - prev_month_sales) / prev_month_sales) * 100, 1)
            else:
                diff_percent = 100.0 if this_month_sales > 0 else 0.0

            cursor.execute("""
                SELECT
                    s.name,
                    SUM(COALESCE(vs.quantity, 1)) AS total_qty,
                    SUM(vs.price * COALESCE(vs.quantity, 1)) AS total_price
                FROM visit_service vs
                JOIN service s ON vs.service_id = s.id
                JOIN visit v ON vs.visit_id = v.id
                WHERE strftime('%Y-%m-%d', v.visited_at) = strftime('%Y-%m-%d', 'now', 'localtime')
                GROUP BY s.id
                ORDER BY total_qty DESC, total_price DESC
                LIMIT 3
            """)
            top3_rows = cursor.fetchall()
            top3_list = [{
                "name": r[0],
                "count": r[1],
                "price": r[2]
            } for r in top3_rows]

            return {
                "today_sales": today_sales,
                "today_visitors": today_visitors,
                "today_customer_spend": today_customer_spend,
                "yesterday_sales": yesterday_sales,
                "yesterday_visitors": yesterday_visitors,
                "avg_daily_sales": avg_daily_sales,
                "today_payments": {
                    "card_amount": t_card,
                    "card_share": card_share,
                    "cash_amount": t_cash,
                    "cash_share": cash_share,
                    "prepaid_amount": t_prepaid,
                    "prepaid_share": prepaid_share,
                    "point_amount": t_point,
                    "point_share": point_share,
                },
                "this_month": curr_month,
                "this_month_sales": this_month_sales,
                "prev_month": prev_month,
                "prev_month_sales": prev_month_sales,
                "diff_percent": diff_percent,
                "top3": top3_list
            }
        except Exception as e:
            print(f"[DB Error] get_daily_sales_analysis: {e}")
            return {
                "today_sales": 0, "today_visitors": 0, "today_customer_spend": 0,
                "yesterday_sales": 0, "yesterday_visitors": 0,
                "avg_daily_sales": 0,
                "today_payments": {
                    "card_amount": 0, "card_share": 0.0,
                    "cash_amount": 0, "cash_share": 0.0,
                    "prepaid_amount": 0, "prepaid_share": 0.0,
                    "point_amount": 0, "point_share": 0.0,
                },
                "this_month": 1, "this_month_sales": 0,
                "prev_month": 12, "prev_month_sales": 0,
                "diff_percent": 0.0, "top3": []
            }
        finally:
            conn.close()

    def get_period_sales_analysis(self, start_date: str, end_date: str, designer_id: str = "all"):
        """기간별 상세 매출 분석"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            params = [start_date, end_date]
            is_all_designers = not designer_id or designer_id == "all"
            designer_where = ""
            res_designer_where = ""
            if not is_all_designers:
                designer_where = " AND v.user_id = ? "
                res_designer_where = " AND r.user_id = ? "
                params.append(int(designer_id))

            cursor.execute(f"""
                SELECT
                    COALESCE(SUM(v.total_amount), 0),
                    COALESCE(SUM(MAX(0, v.total_amount - COALESCE(v.used_prepaid, 0) - COALESCE(v.used_point, 0))), 0),
                    COUNT(DISTINCT v.customer_id),
                    COUNT(DISTINCT v.id),
                    COALESCE(SUM(v.total_duration_minutes), 0),
                    COALESCE(SUM(v.used_point), 0),
                    COALESCE(SUM(v.used_prepaid), 0)
                FROM visit v
                WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
            """, params)
            sales_row = cursor.fetchone()
            total_sales = int(sales_row[0] or 0)
            net_sales = int(sales_row[1] or 0)
            treated_customer_count = int(sales_row[2] or 0)
            visit_count = int(sales_row[3] or 0)
            total_duration = int(sales_row[4] or 0)
            v_used_point = int(sales_row[5] or 0)
            v_used_prepaid = int(sales_row[6] or 0)

            cursor.execute(f"""
                SELECT COUNT(r.id)
                FROM reservation r
                WHERE strftime('%Y-%m-%d', r.reserved_at) BETWEEN ? AND ?
                  AND r.status != '취소' {res_designer_where}
            """, params)
            reserved_count = int(cursor.fetchone()[0] or 0)

            d1 = datetime.strptime(start_date, "%Y-%m-%d")
            d2 = datetime.strptime(end_date, "%Y-%m-%d")
            days_span = max(1, (d2 - d1).days + 1)
            avg_daily_sales = int(total_sales / days_span)
            avg_daily_net_sales = int(net_sales / days_span)

            if is_all_designers:
                contribution = 100.0 if total_sales > 0 else 0.0
            else:
                cursor.execute("""
                    SELECT COALESCE(SUM(total_amount), 0)
                    FROM visit
                    WHERE strftime('%Y-%m-%d', visited_at) BETWEEN ? AND ?
                """, (start_date, end_date))
                all_store_sales = int(cursor.fetchone()[0] or 0)
                if all_store_sales > 0:
                    contribution = round((total_sales / all_store_sales) * 100, 1)
                else:
                    contribution = 100.0 if total_sales > 0 else 0.0

            payments = {"카드": 0, "현금": 0, "선결제": 0, "포인트": 0}
            payment_users = {"카드": set(), "현금": set(), "선결제": set(), "포인트": set()}

            cursor.execute(f"""
                SELECT
                    p.payment_method,
                    COALESCE(p.amount, 0),
                    v.customer_id
                FROM payment p
                JOIN visit v ON p.visit_id = v.id
                WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
            """, params)

            for pm_raw, amt_raw, cust_id in cursor.fetchall():
                pm = (pm_raw or "").lower()
                amt = int(amt_raw or 0)
                if amt <= 0:
                    continue
                if "카드" in pm or "card" in pm:
                    key = "카드"
                elif "현금" in pm or "cash" in pm:
                    key = "현금"
                elif "선결제" in pm or "prepaid" in pm:
                    key = "선결제"
                elif "포인트" in pm or "point" in pm or "적립" in pm:
                    key = "포인트"
                else:
                    key = "카드"
                payments[key] += amt
                if cust_id is not None:
                    payment_users[key].add(cust_id)

            cursor.execute(f"""
                SELECT v.customer_id, COALESCE(v.used_point, 0), COALESCE(v.used_prepaid, 0)
                FROM visit v
                WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                  AND (COALESCE(v.used_point, 0) > 0 OR COALESCE(v.used_prepaid, 0) > 0)
            """, params)
            for cust_id, up, upr in cursor.fetchall():
                if up > 0 and cust_id is not None:
                    payment_users["포인트"].add(cust_id)
                if upr > 0 and cust_id is not None:
                    payment_users["선결제"].add(cust_id)

            if v_used_point > payments["포인트"]:
                payments["포인트"] = v_used_point
            if v_used_prepaid > payments["선결제"]:
                payments["선결제"] = v_used_prepaid

            payment_counts = {k: len(v) for k, v in payment_users.items()}

            trend_data = []
            if days_span == 1:
                query_params = [start_date]
                if not is_all_designers:
                    query_params.append(int(designer_id))

                cursor.execute(f"""
                    SELECT strftime('%H시', v.visited_at) as hr, COALESCE(SUM(v.total_amount), 0)
                    FROM visit v
                    WHERE strftime('%Y-%m-%d', v.visited_at) = ? {designer_where}
                    GROUP BY hr ORDER BY hr ASC
                """, query_params)
                for r in cursor.fetchall():
                    trend_data.append({"label": r[0], "amount": int(r[1] or 0)})

            elif days_span <= 62:
                cursor.execute(f"""
                    SELECT strftime('%Y-%m-%d', v.visited_at) as dt, COALESCE(SUM(v.total_amount), 0)
                    FROM visit v
                    WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                    GROUP BY dt ORDER BY dt ASC
                """, params)
                rows = dict(cursor.fetchall())
                curr = d1
                while curr <= d2:
                    dt_str = curr.strftime("%Y-%m-%d")
                    trend_data.append({"label": dt_str[5:], "amount": int(rows.get(dt_str, 0) or 0)})
                    curr += timedelta(days=1)

            elif days_span <= 180:
                cursor.execute(f"""
                    SELECT strftime('%Y-%W', v.visited_at) as wk, COALESCE(SUM(v.total_amount), 0)
                    FROM visit v
                    WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                    GROUP BY wk ORDER BY wk ASC
                """, params)
                wk_rows = dict(cursor.fetchall())

                curr = d1
                seen_weeks = set()
                while curr <= d2:
                    wk_key = curr.strftime("%Y-%W")
                    if wk_key not in seen_weeks:
                        seen_weeks.add(wk_key)
                        week_of_month = (curr.day - 1) // 7 + 1
                        label = f"{curr.month}월 {week_of_month}주"
                        trend_data.append({"label": label, "amount": int(wk_rows.get(wk_key, 0) or 0)})
                    curr += timedelta(days=1)

            elif days_span <= 1095:
                cursor.execute(f"""
                    SELECT strftime('%Y-%m', v.visited_at) as mn, COALESCE(SUM(v.total_amount), 0)
                    FROM visit v
                    WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                    GROUP BY mn ORDER BY mn ASC
                """, params)
                mn_rows = dict(cursor.fetchall())

                curr_y, curr_m = d1.year, d1.month
                while (curr_y, curr_m) <= (d2.year, d2.month):
                    mn_key = f"{curr_y:04d}-{curr_m:02d}"
                    label = f"{str(curr_y)[2:]}.{curr_m:02d}"
                    trend_data.append({"label": label, "amount": int(mn_rows.get(mn_key, 0) or 0)})
                    if curr_m == 12:
                        curr_y += 1
                        curr_m = 1
                    else:
                        curr_m += 1

            else:
                cursor.execute(f"""
                    SELECT strftime('%Y년', v.visited_at) as yr, COALESCE(SUM(v.total_amount), 0)
                    FROM visit v
                    WHERE strftime('%Y-%m-%d', v.visited_at) BETWEEN ? AND ? {designer_where}
                    GROUP BY yr ORDER BY yr ASC
                """, params)
                for r in cursor.fetchall():
                    trend_data.append({"label": r[0], "amount": int(r[1] or 0)})

            chart_avg_sales = (
                int(sum(item["amount"] for item in trend_data) / len(trend_data))
                if trend_data else 0
            )

            return {
                "total_sales": total_sales,
                "net_sales": net_sales,
                "treated_customer_count": treated_customer_count,
                "reserved_count": reserved_count,
                "visit_count": visit_count,
                "avg_daily_sales": avg_daily_sales,
                "avg_daily_net_sales": avg_daily_net_sales,
                "chart_avg_sales": chart_avg_sales,
                "total_duration": total_duration,
                "contribution": contribution,
                "payments": payments,
                "payment_counts": payment_counts,
                "days_span": days_span,
                "trend_data": trend_data,
            }
        except Exception as e:
            print(f"[DB Error] get_period_sales_analysis: {e}")
            return {
                "total_sales": 0,
                "net_sales": 0,
                "treated_customer_count": 0,
                "reserved_count": 0,
                "visit_count": 0,
                "avg_daily_sales": 0,
                "avg_daily_net_sales": 0,
                "chart_avg_sales": 0,
                "total_duration": 0,
                "contribution": 0.0,
                "payments": {"카드": 0, "현금": 0, "선결제": 0, "포인트": 0},
                "payment_counts": {"카드": 0, "현금": 0, "선결제": 0, "포인트": 0},
                "days_span": 1,
                "trend_data": [],
            }
        finally:
            conn.close()