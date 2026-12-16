import logging

from langchain_core.runnables import Runnable
from langchain_typesafe import ClassifierRequest, ClassifierResponse, Noul, TypeSafeClassifier
from langchain_typesafe.client import (
    TypeSafeAPIConnectionError,
    TypeSafeError,
    TypeSafeInternalServerError,
    TypeSafeRateLimitError,
)

from app.config import settings

logger = logging.getLogger(__name__)

# Passed to JEV verbatim; keep wording unchanged unless the product definition changes.
EATING_UPDATE_CRITERIA = """You are a classifier. Decide whether the user's message is an EATING UPDATE. Answer only "yes" or "no".

A message is an eating update if it meets Rule A or Rule B, and also meets Rule C.

RULE A – Eating statement:
At least one statement in the message clearly says that the USER ate, drank, is eating/drinking, or will eat/drink a specific caloric food or drink. Past, present and future tense all count equally (e.g. "I ate poha", "having tea now", "will eat dal rice tonight", "going to have a banana").

RULE B – Food names only:
The message contains ONLY the names of one or more specific caloric food items, with or without quantity/time and with nothing else (e.g. "egg", "fish", "milk", "prawns", "2 rotis", "chicken leg piece", "goat liver", "cow beef", "vada pav and chai"). This is treated as the user logging what they ate.

RULE C – Specific food:
The food must be a specific, named item. Vague categories with no item name do not count (e.g. "I ate something", "had food", "ate junk", "had lunch", "had snacks").

NOT an eating update:
- A food name placed inside a sentence that is about something else, with no statement that the user ate, is eating, or will eat it. The food word alone is not enough once the message has other content.
  e.g. "tomorrow is thursday vada pav", "vada pav shop is closed", "the weather is nice, pizza"
- Statements that mention food without the user eating it: liking, wanting to know, cooking for others, buying, prices, recipes, cravings without eating, or skipping food.
  e.g. "I love biryani", "how many calories in a dosa?", "bought eggs", "I didn't eat the pizza"
- Eating by anyone other than the user (family, friends, or any other named person).
  e.g. "my mom ate idli", "Rahul is having burger"
- Non-caloric items only (e.g. "water", "black coffee without sugar" if treated as zero calorie, "medicine").

Long messages:
If a long message contains even one statement that meets Rule A and Rule C, it is an eating update, even if the rest of the message is about other things.
e.g. "Had a long meeting today, then ate 2 parathas, now going to sleep" → yes

Examples:
"egg" → yes
"chicken leg piece" → yes
"2 bananas and milk" → yes
"I'll have dal rice tonight" → yes
"eating vada pav right now" → yes
"tomorrow is thursday" → no
"tomorrow is thursday vada pav" → no
"tomorrow is thursday, I'll eat vada pav" → yes
"my brother ate pizza" → no
"I had lunch" → no
"I love paneer" → no"""  # noqa: E501

# JEV's noul is P(yes) in [0, 1]; strictly above this counts as an eating update.
EATING_UPDATE_THRESHOLD = 0.75

TIMEOUT_SECONDS = 10.0
# Retry only transient failures (network, timeouts, 429, 5xx); a bad key or request won't heal.
RETRYABLE_ERRORS = (TypeSafeAPIConnectionError, TypeSafeRateLimitError, TypeSafeInternalServerError)
MAX_ATTEMPTS = 3


class ClassificationError(Exception):
    """JEV could not classify the transcript (misconfiguration or API failure)."""


class NotEatingUpdateError(Exception):
    """JEV judged the transcript not to be an eating update."""


# One long-lived classifier (and HTTP connection pool) per process, created on first use so
# a missing API key fails the request rather than app startup; closed on app shutdown.
_classifier: TypeSafeClassifier | None = None
_runnable: Runnable[ClassifierRequest, ClassifierResponse] | None = None


def _get_runnable() -> Runnable[ClassifierRequest, ClassifierResponse]:
    global _classifier, _runnable
    if _runnable is None:
        try:
            _classifier = TypeSafeClassifier(
                api_key=settings.typesafe_api_key or "", timeout=TIMEOUT_SECONDS
            )
        except ValueError as e:  # raised for a missing API key
            raise ClassificationError(str(e)) from e
        _runnable = _classifier.with_retry(
            retry_if_exception_type=RETRYABLE_ERRORS,
            wait_exponential_jitter=True,
            stop_after_attempt=MAX_ATTEMPTS,
        )
    return _runnable


async def close_client() -> None:
    global _classifier, _runnable
    if _classifier is not None and _classifier.async_client is not None:
        await _classifier.async_client.aclose()
    _classifier = _runnable = None


async def eating_update_probability(transcript: str) -> float:
    """Ask JEV how likely the transcript is an eating update. Raises ClassificationError."""
    try:
        response = await _get_runnable().ainvoke(
            {
                "state": transcript,
                "questions": {"is_eating_update": Noul(instructions=EATING_UPDATE_CRITERIA)},
            },
            config={"run_name": "eating_update_classifier"},
        )
    except TypeSafeError as e:
        raise ClassificationError(str(e)) from e
    probability = response.nouls["is_eating_update"].noul
    logger.debug("JEV eating-update probability=%.3f model=%s", probability, response.model)
    return probability


async def is_eating_update(transcript: str) -> bool:
    return await eating_update_probability(transcript) > EATING_UPDATE_THRESHOLD
