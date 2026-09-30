import logging
import base64
import urllib.parse
import urllib.request
import urllib.error
import json
import os
import re
from typing import Dict, Any
from dotenv import dotenv_values
from app.core.config import settings

logger = logging.getLogger(__name__)


async def send_whatsapp_alert(
    recipient_phone: str,
    message_body: str
) -> Dict[str, Any]:
    """
    Plug-and-play WhatsApp alert dispatcher.
    - Dynamically checks .env at runtime so credentials edited live are detected immediately.
    - Cleans phone numbers to strict E.164 format.
    - Catches Twilio HTTP errors and returns detailed diagnostic messages.
    """
    # Dynamically re-read .env file to support live edits without restarting uvicorn
    env_vars = dotenv_values(".env")
    account_sid = (env_vars.get("TWILIO_ACCOUNT_SID") or os.getenv("TWILIO_ACCOUNT_SID") or settings.TWILIO_ACCOUNT_SID or "").strip()
    auth_token = (env_vars.get("TWILIO_AUTH_TOKEN") or os.getenv("TWILIO_AUTH_TOKEN") or settings.TWILIO_AUTH_TOKEN or "").strip()
    from_number = (env_vars.get("TWILIO_WHATSAPP_NUMBER") or os.getenv("TWILIO_WHATSAPP_NUMBER") or settings.TWILIO_WHATSAPP_NUMBER or "+14155238886").strip()

    if account_sid and auth_token and len(account_sid) > 10 and len(auth_token) > 10:
        try:
            # Clean recipient phone to strict E.164 (e.g. "+91 98765 43210" -> "+919876543210")
            cleaned_phone = re.sub(r"[^\d+]", "", recipient_phone.strip())
            if not cleaned_phone.startswith("+"):
                cleaned_phone = f"+{cleaned_phone}"

            logger.info(f"Twilio credentials active. Dispatching live WhatsApp message to {cleaned_phone}")

            if not from_number.startswith("whatsapp:"):
                from_number_formatted = f"whatsapp:{from_number}"
            else:
                from_number_formatted = from_number

            to_number_formatted = f"whatsapp:{cleaned_phone}" if not cleaned_phone.startswith("whatsapp:") else cleaned_phone

            url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
            data = urllib.parse.urlencode({
                "From": from_number_formatted,
                "To": to_number_formatted,
                "Body": message_body
            }).encode("utf-8")

            credentials = f"{account_sid}:{auth_token}"
            encoded_credentials = base64.b64encode(credentials.encode("ascii")).decode("ascii")

            req = urllib.request.Request(
                url,
                data=data,
                headers={
                    "Authorization": f"Basic {encoded_credentials}",
                    "Content-Type": "application/x-www-form-urlencoded"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=12) as response:
                res_body = json.loads(response.read().decode("utf-8"))
                return {
                    "status": "sent",
                    "provider": "twilio_live",
                    "sid": res_body.get("sid"),
                    "recipient": cleaned_phone
                }
        except urllib.error.HTTPError as http_err:
            try:
                err_body = json.loads(http_err.read().decode("utf-8"))
                err_msg = err_body.get("message", str(http_err))
                err_code = str(err_body.get("code", ""))
            except Exception:
                err_msg = str(http_err)
                err_code = ""

            logger.error(f"Twilio HTTP Error {http_err.code} ({err_code}): {err_msg}")

            # Twilio Error 21654: ContentSid Required (Meta 24-hour window restriction)
            if err_code == "21654" or "ContentSid" in err_msg:
                # Attempt fallback dispatch via Twilio SMS (without whatsapp: prefix)
                try:
                    from_clean = re.sub(r"[^\d+]", "", from_number)
                    sms_url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
                    sms_data = urllib.parse.urlencode({
                        "From": from_clean,
                        "To": cleaned_phone,
                        "Body": message_body
                    }).encode("utf-8")
                    sms_req = urllib.request.Request(
                        sms_url,
                        data=sms_data,
                        headers={
                            "Authorization": f"Basic {encoded_credentials}",
                            "Content-Type": "application/x-www-form-urlencoded"
                        },
                        method="POST"
                    )
                    with urllib.request.urlopen(sms_req, timeout=10) as sms_res:
                        sms_body = json.loads(sms_res.read().decode("utf-8"))
                        return {
                            "status": "sent",
                            "provider": "twilio_sms_fallback",
                            "sid": sms_body.get("sid"),
                            "recipient": cleaned_phone
                        }
                except Exception as sms_err:
                    logger.warning(f"SMS fallback also failed: {sms_err}")

                return {
                    "status": "error",
                    "provider": "twilio_live",
                    "detail": "Twilio Error (21654): WhatsApp 24-hour session expired. Please send 'join <sandbox-word>' or 'Hi' to +14155238886 on WhatsApp to activate your session."
                }

            return {
                "status": "error",
                "provider": "twilio_live",
                "detail": f"Twilio Error ({err_code}): {err_msg}"
            }

        except Exception as err:
            logger.error(f"Failed to dispatch live Twilio WhatsApp message: {err}")
            return {
                "status": "error",
                "provider": "twilio_live",
                "detail": str(err)
            }

    # Fallback when credentials are missing in .env
    logger.info(f"[WHATSAPP SIMULATOR] Destination: {recipient_phone} | Message: {message_body}")
    return {
        "status": "warning",
        "provider": "simulator_fallback",
        "detail": "TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are empty in backend/.env. Please paste your Twilio credentials into backend/.env and save the file."
    }

