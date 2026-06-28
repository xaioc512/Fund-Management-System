"""Analysis report exporter — HTML format."""

from datetime import datetime


def export_html(analysis: dict) -> str:
    """Convert analysis result to HTML report."""
    raw = analysis.get("raw_response", {}) or {}
    parsed = raw.get("parsed", {}) if isinstance(raw, dict) else {}
    multi_agent = raw.get("multi_agent", {}) if isinstance(raw, dict) else {}
    final = multi_agent.get("final_output", parsed) if multi_agent else parsed

    fund_analyses = final.get("fund_analyses", [])
    node_timings = multi_agent.get("node_timings", {})
    messages = multi_agent.get("messages", [])

    rows = ""
    for fa in fund_analyses:
        rec = fa.get("recommendation", "持有")
        color = "#34c759" if rec == "加仓" else ("#ff3b30" if rec == "减仓" else "#aeaeb2")
        rows += f"""
        <tr>
          <td>{fa.get('fund_name', '')} ({fa.get('fund_code', '')})</td>
          <td style="color:{color};font-weight:700">{rec} {fa.get('suggested_action_ratio', 0)*100:+.0f}%</td>
          <td>{fa.get('sentiment', 'neutral')}</td>
          <td>{fa.get('score', 0)}</td>
          <td>{fa.get('risk_level', '中')}</td>
          <td style="font-size:13px">{fa.get('reasoning', '')}</td>
        </tr>"""

    agent_steps = ""
    for msg in messages:
        agent_steps += f"<li><b>[{msg.get('role', '')}]</b>: {msg.get('content', '')}</li>"

    timing_rows = ""
    for node, sec in node_timings.items():
        timing_rows += f"<tr><td>{node}</td><td>{sec:.2f}s</td></tr>"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>AI 持仓分析报告</title>
<style>
body {{ font-family: -apple-system, sans-serif; max-width: 800px; margin: 0 auto; padding: 40px 20px; color: #1d1d1f }}
h1 {{ font-size: 28px; margin-bottom: 4px }}
.date {{ color: #7a7a7a; font-size: 14px; margin-bottom: 24px }}
h2 {{ font-size: 20px; margin-top: 32px; border-bottom: 2px solid #0066cc; padding-bottom: 8px }}
table {{ width: 100%; border-collapse: collapse; margin: 16px 0 }}
th,td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid #e0e0e0; font-size: 14px }}
th {{ background: #f5f5f7; font-weight: 600 }}
.summary {{ background: #f5f5f7; padding: 16px 20px; border-radius: 12px; margin: 16px 0 }}
.strategy {{ padding: 12px 16px; border-left: 4px solid #0066cc; margin: 16px 0; background: #f0f5ff }}
.warning {{ padding: 12px 16px; border-left: 4px solid #ff9f0a; margin: 16px 0; background: #fff8f0 }}
ul {{ padding-left: 20px }}
li {{ margin-bottom: 6px; font-size: 14px }}
</style>
</head>
<body>
<h1>AI 持仓分析报告</h1>
<p class="date">生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>

<div class="summary">
  <p style="font-size:16px;font-weight:600;margin-bottom:8px">组合评估: {final.get('overall_sentiment', 'neutral')}</p>
  <p>{final.get('portfolio_summary', '')}</p>
</div>

<div class="strategy">
  <p style="font-weight:600">📋 整体策略</p>
  <p>{final.get('overall_strategy', '')}</p>
</div>

{f'<div class="warning"><p style="font-weight:600">⚠️ 风险提示</p><p>{final.get("portfolio_risk", "")}</p><p>{final.get("concentration_warning", "")}</p></div>' if final.get('concentration_warning') else ''}

<h2>📊 基金分析</h2>
<table>
  <tr><th>基金</th><th>建议操作</th><th>情绪</th><th>评分</th><th>风险</th><th>分析</th></tr>
  {rows}
</table>

<h2>🤖 分析过程</h2>
<ol>{agent_steps}</ol>

<h2>⏱️ Agent 耗时</h2>
<table><tr><th>Agent</th><th>耗时</th></tr>{timing_rows}</table>

<p style="color:#7a7a7a;font-size:12px;margin-top:32px;text-align:center">由 FundMgr AI Agent 自动生成 · Powered by LangGraph + DeepSeek</p>
</body>
</html>"""
    return html
