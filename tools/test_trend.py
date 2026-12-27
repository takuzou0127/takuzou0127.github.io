from datetime import date
import trend as t
assert t.ust('Date,"10 Yr"\n12/24/2026,5.04\n11/20/2026,4.80\n', "10 Yr")[-1] == (date(2026, 12, 24), 5.04)
assert t.jgb("R8.12.24," + ",".join(["1"] * 9) + ",2.774,3\n※注,,\n") == [(date(2026, 12, 24), 2.774)]
assert t.fx("<td>18-DEC-26</td><td>161.70</td><td>21-DEC-26</td><td>ND</td>") == [(date(2026, 12, 18), 161.70)]
r = [(date(2026, 11, 20), 4.8), (date(2026, 12, 24), 5.04)]
assert "上がっている" in t.compare(r, 0.1, date(2026, 12, 28))
assert "横ばい" in t.compare(r, 0.3, date(2026, 12, 28)) and "⚠️" in t.compare(r, 0.1, date(2027, 1, 9))
assert t.streak([(1, 5.1), (2, 5.0), (3, 5.02), (4, 5.04)], 5.0) == 2
print("ok")
