"""Makes the page for the friends' link: web/site/index.html inside a full document. Writes tools/out/index.html."""
import os
H = os.path.dirname(os.path.abspath(__file__)) + "/"
os.makedirs(H + "out", exist_ok=True)
open(H + "out/index.html", "w").write(open(H + "head.html").read() + open(H + "../web/site/index.html").read() + "\n</body></html>")
print("tools/out/index.html is ready")
