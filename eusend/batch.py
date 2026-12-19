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

        Validation or quota checks can reject the whole request. Retry the full
        unchanged array in order with the same idempotency_key while the original
        email records exist. Use a new key for a subset of confirmed failures.
        With retries enabled the SDK supplies a key per call by default.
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
