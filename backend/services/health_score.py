"""持仓健康度评分引擎 — 12 维度评分，纯计算不调用 AI。"""

import math
from backend.database import async_session
from backend.models.holding import Holding
from backend.models.fund import Fund
from sqlalchemy import select as sa_select


async def compute_health_score() -> dict:
    """Compute 12-dimension portfolio health score. Returns scores + radar data."""
    async with async_session() as db:
        hr = await db.execute(sa_select(Holding))
        holdings = hr.scalars().all()

        if not holdings:
            return {"error": "No holdings"}

        # Gather fund data and compute metrics
        total_value = 0.0
        items = []
        for h in holdings:
            fr = await db.execute(sa_select(Fund).where(Fund.code == h.fund_code))
            fund = fr.scalar_one_or_none()
            nav = float(fund.nav_estimate or fund.nav_current or 0) if fund else 0
            value = float(h.current_shares) * nav
            cost = float(h.buy_amount)
            pl_pct = (value - cost) / cost * 100 if cost > 0 else 0
            total_value += value
            items.append({
                "fund_code": h.fund_code, "fund_name": fund.name if fund else h.fund_code,
                "value": value, "cost": cost, "pl_pct": pl_pct,
                "fund": fund,
            })

        # Sort by value
        items.sort(key=lambda x: x["value"], reverse=True)
        n = len(items)

        # ── Dimension 1: Concentration (Top3) ──
        top3 = sum(it["value"] for it in items[:3]) / total_value * 100 if total_value > 0 else 100
        conc_score = max(0, 100 - top3 * 2)  # 50%+ top3 = 0, 0% = 100

        # ── Dimension 2: Sector Diversity ──
        sector_set = set()
        for it in items:
            f = it["fund"]
            if f and f.fund_type:
                sector_set.add(f.fund_type)
            if f and f.top_stocks:
                for s in (f.top_stocks or [])[:5]:
                    sector_set.add(s.get("code", "")[:2])  # rough sector grouping
        div_score = min(100, len(sector_set) * 15)

        # ── Dimension 3: Volatility ──
        avg_vol = 0.0
        vol_count = 0
        for it in items:
            nav_hist = (it["fund"].nav_history or []) if it["fund"] else []
            navs = [n.get("nav", 0) for n in sorted(nav_hist, key=lambda x: str(x.get("date", "")))[-60:] if n.get("nav", 0) > 0]
            if len(navs) > 5:
                rets = [math.log(navs[i] / navs[i - 1]) for i in range(1, len(navs))]
                if rets:
                    vol = math.sqrt(sum((r - sum(rets) / len(rets)) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252)
                    avg_vol += vol
                    vol_count += 1
        avg_vol = avg_vol / vol_count if vol_count > 0 else 0.5
        vol_score = max(0, 100 - avg_vol * 100)  # 0% vol = 100, 100% vol = 0

        # ── Dimension 4: Max Drawdown ──
        max_dd = 0.0
        for it in items:
            nav_hist = (it["fund"].nav_history or []) if it["fund"] else []
            navs = [n.get("nav", 0) for n in sorted(nav_hist, key=lambda x: str(x.get("date", "")))[-252:] if n.get("nav", 0) > 0]
            if navs:
                peak = navs[0]
                for v in navs:
                    if v > peak: peak = v
                    dd = (peak - v) / peak * 100
                    if dd > max_dd: max_dd = dd
        dd_score = max(0, 100 - max_dd * 2)

        # ── Dimension 5: Sharpe Ratio ──
        avg_sharpe = 0.0
        for it in items:
            nav_hist = (it["fund"].nav_history or []) if it["fund"] else []
            navs = [n.get("nav", 0) for n in sorted(nav_hist, key=lambda x: str(x.get("date", "")))[-252:] if n.get("nav", 0) > 0]
            if len(navs) > 5:
                rets = [(navs[i] - navs[i - 1]) / navs[i - 1] for i in range(1, len(navs)) if navs[i - 1] > 0]
                if rets and len(rets) > 1:
                    mean = sum(rets) / len(rets)
                    std = math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1))
                    if std > 0:
                        avg_sharpe += (mean / std) * math.sqrt(252)
        sharpe_score = min(100, max(0, avg_sharpe * 20 + 50))

        # ── Dimension 6: Win Rate ──
        win_count = sum(1 for it in items if it["pl_pct"] > 0)
        win_score = win_count / n * 100 if n > 0 else 0

        # ── Dimension 7: Total Return ──
        total_pl = sum(it["value"] - it["cost"] for it in items)
        total_cost = sum(it["cost"] for it in items)
        total_ret = total_pl / total_cost * 100 if total_cost > 0 else 0
        ret_score = min(100, max(0, total_ret * 2 + 50))

        # ── Dimension 8: Fund Ranking ──
        rank_score = 0.0
        for it in items:
            f = it["fund"]
            if f and f.rank_info and f.rank_info.get("percentile"):
                rank_score += max(0, 100 - f.rank_info["percentile"])
        rank_score = rank_score / n if n > 0 else 50

        # ── Dimension 9: Manager Quality ──
        mgr_score = 0.0
        for it in items:
            f = it["fund"]
            if f and f.fund_manager and f.fund_manager.get("star"):
                mgr_score += f.fund_manager["star"] * 20
        mgr_score = mgr_score / n if n > 0 else 50

        # ── Dimension 10: Position Balance ──
        weights = [it["value"] / total_value for it in items] if total_value > 0 else []
        ideal = 1.0 / max(n, 1)
        balance_dev = sum(abs(w - ideal) for w in weights) / 2
        balance_score = max(0, 100 - balance_dev * 150)

        # ── Dimension 11: Momentum ──
        momentum_score = 0.0
        for it in items:
            nav_hist = (it["fund"].nav_history or []) if it["fund"] else []
            navs = [n.get("nav", 0) for n in sorted(nav_hist, key=lambda x: str(x.get("date", "")))[-60:] if n.get("nav", 0) > 0]
            if len(navs) > 20:
                trend = (navs[-1] / navs[-20] - 1) * 100
                momentum_score += max(0, min(100, trend * 5 + 50))
        momentum_score = momentum_score / n if n > 0 else 50

        # ── Dimension 12: Cost Efficiency ──
        cost_score = min(100, max(0, total_ret / 10 * 20 + 50)) if total_cost > 0 else 50

        # ── Overall Score ──
        dimensions = {
            "concentration": {"label": "集中度风险", "score": round(conc_score, 1), "weight": 10},
            "diversification": {"label": "行业分散", "score": round(div_score, 1), "weight": 8},
            "volatility": {"label": "波动控制", "score": round(vol_score, 1), "weight": 10},
            "max_drawdown": {"label": "回撤控制", "score": round(dd_score, 1), "weight": 10},
            "sharpe": {"label": "风险调整收益", "score": round(sharpe_score, 1), "weight": 10},
            "win_rate": {"label": "胜率", "score": round(win_score, 1), "weight": 8},
            "total_return": {"label": "综合收益", "score": round(ret_score, 1), "weight": 10},
            "ranking": {"label": "同类排名", "score": round(rank_score, 1), "weight": 8},
            "manager": {"label": "基金经理", "score": round(mgr_score, 1), "weight": 6},
            "balance": {"label": "仓位均衡", "score": round(balance_score, 1), "weight": 8},
            "momentum": {"label": "动量趋势", "score": round(momentum_score, 1), "weight": 6},
            "cost_efficiency": {"label": "成本效率", "score": round(cost_score, 1), "weight": 6},
        }

        total_weight = sum(d["weight"] for d in dimensions.values())
        overall = sum(d["score"] * d["weight"] for d in dimensions.values()) / total_weight if total_weight > 0 else 0

        # Health grade
        if overall >= 80: grade = "优秀"
        elif overall >= 65: grade = "良好"
        elif overall >= 50: grade = "一般"
        elif overall >= 35: grade = "较差"
        else: grade = "危险"

        return {
            "overall_score": round(overall, 1),
            "grade": grade,
            "dimensions": dimensions,
            "portfolio_stats": {
                "holdings": n, "total_value": round(total_value, 2),
                "total_return_pct": round(total_ret, 2),
                "win_count": win_count, "loss_count": n - win_count,
            },
        }
