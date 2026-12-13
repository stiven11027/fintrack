import json
import time
from urllib import parse as urllib_parse
from urllib import request as urllib_request

import jwt

from .config import get_settings

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

def _access_token() -> tuple[str, str] | None:
    settings = get_settings()
    if not settings.fcm_project_id or not settings.fcm_service_account_json:
        return None
    try:
        account = json.loads(settings.fcm_service_account_json)
        now = int(time.time())
        assertion = jwt.encode({"iss": account["client_email"], "scope": FCM_SCOPE, "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}, account["private_key"], algorithm="RS256")
        body = urllib_parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}).encode()
        req = urllib_request.Request("https://oauth2.googleapis.com/token", data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
        with urllib_request.urlopen(req, timeout=8) as response:
            token = json.loads(response.read().decode("utf-8")).get("access_token")
        return token, settings.fcm_project_id
    except (KeyError, OSError, ValueError, jwt.PyJWTError):
        return None

def send_push(tokens: list[str], title: str, body: str) -> int:
    credentials = _access_token()
    if credentials is None:
        return 0
    access_token, project_id = credentials
    sent = 0
    for token in tokens:
        payload = json.dumps({"message": {"token": token, "notification": {"title": title, "body": body}}}).encode()
        request = urllib_request.Request(f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send", data=payload, headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}, method="POST")
        try:
            with urllib_request.urlopen(request, timeout=8):
                sent += 1
        except OSError:
            continue
    return sent
