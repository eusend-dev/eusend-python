from typing import Any, Dict, List, Optional, cast

from eusend._compat import NotRequired, TypedDict

from eusend._util import prepare_email_payload
from eusend.emails import Emails
from eusend.request import Request, with_generated_idempotency_key


class Batch:
    class BatchItemResult(TypedDict):
        id: NotRequired[str]
        error: NotRequired[str]
        code: NotRequired[str]

    class SendResponse(TypedDict):
        data: List["Batch.BatchItemResult"]

    @classmethod
    def send(
        cls, params: List[Emails.SendParams], options: Optional[Emails.SendOptions] = None
    ) -> "Batch.SendResponse":
        """Send up to 100 emails in one request.

        Attachments and scheduling are not supported on the batch endpoint and
        are stripped from each item — send those individually via ``Emails.send``.
        The result maps positionally to the input: queued items carry ``id``,
        rejected items carry ``error`` and ``code``.

        Pass ``options={"idempotency_key": ...}`` to make the batch safe to retry. The
        key is applied per item by position, so a retry must keep the items in the same
        order. The SDK generates a key per call when you pass none, which covers its own
        retries.
        """
        payload = [
            prepare_email_payload(cast(Dict[str, Any], p), allow_scheduling=False) for p in params
        ]
        return Request[Batch.SendResponse](
            path="/emails/batch",
            params=cast(List[Any], payload),
            verb="post",
            options=with_generated_idempotency_key(cast(Optional[Dict[str, Any]], options)),
        ).perform_with_content()
