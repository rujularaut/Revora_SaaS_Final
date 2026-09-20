import logging
import base64
import urllib.parse
import urllib.request
import json
from typing import Dict, Any
from app.core.config import settings

logger = logging.getLogger(__name__)


async def send_whatsapp_alert(
    recipient_phone: str,
    message_body: str
) -> Dict[str, Any]:
    """
    Plug-and-play WhatsApp alert dispatcher.
    - Dispatches live SMS/WhatsApp message via Twilio if TWILIO_ACCOUNT_SID & TWILIO_AUTH_TOKEN are present in env.
    - Safely simulates delivery with clean log output if credentials are missing.
    """
    if (
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_WHATSAPP_NUMBER
    ):
        try:
            logger.info(f"Twilio credentials found. Dispatching WhatsApp message to {recipient_phone}")
            account_sid = settings.TWILIO_ACCOUNT_SID
            auth_token = settings.TWILIO_AUTH_TOKEN
            from_number = settings.TWILIO_WHATSAPP_NUMBER
            if not from_number.startswith("whatsapp:"):
                from_number = f"whatsapp:{from_number}"
                
            to_number = recipient_phone if recipient_phone.startswith("whatsapp:") else f"whatsapp:{recipient_phone}"
            
            url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
            data = urllib.parse.urlencode({
                "From": from_number,
                "To": to_number,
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
            with urllib.request.urlopen(req, timeout=10) as response:
                res_body = json.loads(response.read().decode("utf-8"))
                return {
                    "status": "sent",
                    "provider": "twilio_live",
                    "sid": res_body.get("sid")
                }
        except Exception as err:
            logger.error(f"Failed to dispatch live Twilio WhatsApp message: {err}")
            return {
                "status": "error",
                "provider": "twilio_live",
                "detail": str(err)
            }

    # Simulated fallback delivery
    logger.info(f"[WHATSAPP SIMULATOR] Destination: {recipient_phone} | Message: {message_body}")
    return {
        "status": "sent",
        "provider": "simulator_fallback",
        "note": "Configure TWILIO_ACCOUNT_SID & TWILIO_AUTH_TOKEN in .env for live SMS/WhatsApp dispatching."
    }
