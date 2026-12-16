"""Run from repository root with python -m synthetic.check. No model."""
import json
import os
import re
from pathlib import Path
from unittest.mock import patch

os.environ["XY_TEST_PROFILE"] = "SyntheticPractice"
from live_web import w, wait, js
from PySide6.QtWidgets import QMessageBox
from xy import request


def solve(i, task, tables):
    numbers = [int(x) for x in re.findall(r"\d+", task)]
    rows = tables[0] if tables else []
    if i == 0:
        return {"发车时间": next(t for city, period, t in rows if city in task and period in task)}
    if i == 1:
        jobs = [(int(pay.split("–")[0]), code) for code, city, pay, status in rows
                if city in task and status == "在招"]
        return {"岗位编号": max(pair for pair in jobs if pair[0] >= numbers[0])[1]}
    if i == 2:
        return {"站点": task.split()[1], "时段": task.split()[3], "人数": str(numbers[0])}
    if i == 3:
        costs = {k: int(re.search(r"\d+", v)[0]) for k, v in rows}
        return {"金额": str(numbers[0]*costs["全票"] + costs["配送费"] - costs["优惠券"])}
    code = dict(rows)["潮汐"]
    room = next(r for k, version, r in tables[1] if k == code and version == "现行")
    return {"活动代码": code, "会场": room}


def call(action, fields):
    events = []
    result = request(["web", "form", action, "--fields", json.dumps(fields, ensure_ascii=False)], w, events.append)
    for _ in range(120):
        wait(25)
        if not getattr(w, "cli_pending", None):
            return (events[-1] if events else result)["status"]
    raise TimeoutError(action)


def run():
    wait(650)
    w.web.setHtml(Path(__file__).with_name("index.html").read_text(encoding="utf8"))
    wait(700)
    failed = []
    for seed in (1, 37, 982):
        js(w.web, f"(()=>{{let s=document.querySelector('#seed');s.value={seed};s.dispatchEvent(new Event('change'))}})()")
        for i in range(5):
            js(w.web, f"document.querySelectorAll('nav button')[{i}].click()")
            assert js(w.web, "document.querySelector('#code').innerText") == f"SYN / {seed} / 0{i+1}"
            task, tables = js(w.web, """[document.querySelector('h2').innerText,
                [...document.querySelectorAll('table')].map(t=>[...t.rows].slice(1).map(
                row=>[...row.cells].map(c=>c.innerText)))]""")
            fields = solve(i, task, tables)
            check = "(document.querySelector('#check').click(),document.querySelector('output').value)"
            assert js(w.web, check).startswith("请复查")
            with patch.object(QMessageBox, "exec", return_value=QMessageBox.Yes):
                statuses = [call(action, fields) for action in ("batch", "verify")]
            result = js(w.web, check)
            print(seed, i+1, statuses, ascii(result), flush=True)
            if statuses != ["verified"]*2 or result != "已通过 ✓":
                failed.append((seed, i+1))
    if failed:
        raise AssertionError(failed)
    w.web.setHtml("""
        <input type=password aria-label="Secret">
        <input type=text autocomplete="one-time-code" aria-label="Code">
        <input type=text aria-label="Twin"><input aria-label="Twin">
        <input type=text aria-label="Plain">
    """)
    wait(600)
    with patch.object(QMessageBox, "exec", return_value=QMessageBox.Yes):
        for key in ("Secret", "Code", "Twin"):
            assert call("batch", {key: "123"}) == "unverified"
        assert js(w.web, "[...document.querySelectorAll('input')].every(e=>!e.value)")
        assert call("batch", {"Plain": "ok"}) == "verified"
    print("guard checks OK")


if __name__ == "__main__":
    try:
        run()
    finally:
        w.shutdown()
