"""Diagnostic: show which account the IG_TOKEN belongs to (never prints the token)."""
import json, os, urllib.request, urllib.parse, urllib.error
T = os.environ["IG_TOKEN"].strip()
print("token prefix:", T[:4], "length:", len(T))
def get(base, path, fields):
    url = f"{base}/{path}?" + urllib.parse.urlencode({"fields": fields, "access_token": T})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            out = json.load(r)
    except urllib.error.HTTPError as e:
        out = {"HTTP": e.code, "body": e.read().decode(errors="replace")[:300]}
    print(f"{base.split('//')[1]} /{path} ->", json.dumps(out).replace(T, "***"))
get("https://graph.facebook.com/v27.0", "me", "id,name")
get("https://graph.facebook.com/v27.0", "me/accounts", "name,instagram_business_account")
get("https://graph.facebook.com/v27.0", "17841436317512489", "username")
get("https://graph.instagram.com/v27.0", "me", "user_id,username")
