import SharedAIEngine as shared_memory
import copy
import os
import urllib.request
import urllib.error
import json
import time
import uuid
from datetime import datetime, timezone

with open(
    "Gemini API Key.py",
    "r",
    encoding="utf-8"
) as file:

    API_KEY = file.read().strip()


url = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.5-flash-lite:generateContent"
)


SHORT_TERM_FILE = "Gemini Short-Term Memory.json"
FAILED_REVIEWS_FILE = "Gemini Failed Reviews.json"


# Short-term memory settings

MAX_ACTIVE_EXCHANGES = 20
KEEP_ACTIVE_EXCHANGES = 15
SUMMARIZE_BATCH_EXCHANGES = 5


def save_json(filename, data):

    temp_filename = filename + ".tmp"

    # Write the new data to a temporary file.

    with open(
        temp_filename,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

        file.flush()
        os.fsync(file.fileno())

    # Replace the original only after writing succeeds.

    os.replace(
        temp_filename,
        filename
    )

    # Verify that the saved file matches the intended data.

    with open(
        filename,
        "r",
        encoding="utf-8"
    ) as file:

        saved_data = json.load(file)

    if saved_data != data:

        raise ValueError(
            "Saved file does not match the intended data!"
        )


def load_failed_reviews():

    try:

        with open(
            FAILED_REVIEWS_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            queue = json.load(file)

    except FileNotFoundError:

        queue = {
            "reviews": []
        }

    # Validate using the same rules as saving.

    if (
        not isinstance(queue, dict)
        or set(queue.keys()) != {"reviews"}
        or not isinstance(queue["reviews"], list)
    ):

        raise ValueError(
            "Failed-review queue integrity check failed."
        )

    required_fields = {
        "review_id",
        "timestamp",
        "user_input",
        "reply",
        "attempts",
        "last_attempt",
        "last_error"
    }

    seen_ids = set()

    for review in queue["reviews"]:

        if (
            not isinstance(review, dict)
            or set(review.keys()) != required_fields
        ):

            raise ValueError(
                "Invalid failed-review entry."
            )

        review_id = review["review_id"]

        if (
            not isinstance(review_id, str)
            or not review_id.strip()
        ):

            raise ValueError(
                "Invalid review ID."
            )

        if review_id in seen_ids:

            raise ValueError(
                "Duplicate review ID."
            )

        seen_ids.add(review_id)

        if (
            not isinstance(review["timestamp"], str)
            or not review["timestamp"].strip()
        ):

            raise ValueError(
                "Invalid review timestamp."
            )

        if not isinstance(review["user_input"], str):

            raise ValueError(
                "Invalid queued user message."
            )

        if not isinstance(review["reply"], str):

            raise ValueError(
                "Invalid queued assistant reply."
            )

        attempts = review["attempts"]

        if (
            type(attempts) is not int
            or attempts < 0
        ):

            raise ValueError(
                "Invalid review attempt count."
            )

        if (
            review["last_attempt"] is not None
            and not isinstance(
                review["last_attempt"],
                str
            )
        ):

            raise ValueError(
                "Invalid last-attempt timestamp."
            )

        if (
            review["last_error"] is not None
            and not isinstance(
                review["last_error"],
                str
            )
        ):

            raise ValueError(
                "Invalid last error."
            )

    return queue



def save_failed_reviews(queue):

    # Validate the overall queue structure.

    if (
        not isinstance(queue, dict)
        or set(queue.keys()) != {"reviews"}
        or not isinstance(queue["reviews"], list)
    ):

        raise ValueError(
            "Invalid failed-review queue."
        )

    # Validate every individual review.

    required_fields = {
        "review_id",
        "timestamp",
        "user_input",
        "reply",
        "attempts",
        "last_attempt",
        "last_error"
    }

    seen_ids = set()

    for review in queue["reviews"]:

        if not isinstance(review, dict):

            raise ValueError(
                "Invalid failed-review entry."
            )

        if set(review.keys()) != required_fields:

            raise ValueError(
                "Invalid failed-review fields."
            )

        review_id = review["review_id"]

        if (
            not isinstance(review_id, str)
            or not review_id.strip()
        ):

            raise ValueError(
                "Invalid review ID."
            )

        if review_id in seen_ids:

            raise ValueError(
                "Duplicate review ID."
            )

        seen_ids.add(review_id)

        if (
            not isinstance(review["timestamp"], str)
            or not review["timestamp"].strip()
        ):

            raise ValueError(
                "Invalid review timestamp."
            )

        if (
            not isinstance(review["user_input"], str)
            or not isinstance(review["reply"], str)
        ):

            raise ValueError(
                "Invalid review content."
            )

        attempts = review["attempts"]

        if (
            isinstance(attempts, bool)
            or not isinstance(attempts, int)
            or attempts < 0
        ):

            raise ValueError(
                "Invalid retry attempt count."
            )

        if (
            review["last_attempt"] is not None
            and not isinstance(
                review["last_attempt"],
                str
            )
        ):

            raise ValueError(
                "Invalid last-attempt timestamp."
            )

        if (
            review["last_error"] is not None
            and not isinstance(
                review["last_error"],
                str
            )
        ):

            raise ValueError(
                "Invalid last error."
            )

    # Save only after all validation succeeds.

    save_json(
        FAILED_REVIEWS_FILE,
        queue
    )


def enqueue_failed_review(
    user_input,
    reply,
    error=None
):
    queue = load_failed_reviews()

    review = {
        "review_id": str(uuid.uuid4()),
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds"),
        "user_input": user_input,
        "reply": reply,
        "attempts": 0,
        "last_attempt": None,
        "last_error": (
            str(error)
            if error is not None
            else "Memory review failed."
        )
    }

    queue["reviews"].append(review)

    save_failed_reviews(queue)

    print(
        "Failed memory review added to queue."
    )

    return review["review_id"]
    

def test_failed_review_queue():
    print("\nStarting failed-review queue tests...\n")

    global FAILED_REVIEWS_FILE

    original_filename = FAILED_REVIEWS_FILE

    test_filename = (
        "Gemini Failed Reviews Test-"
        + str(uuid.uuid4())
        + ".json"
    )

    FAILED_REVIEWS_FILE = test_filename

    try:
        # Test 1: A new queue should be empty.
        queue = load_failed_reviews()

        assert queue == {"reviews": []}

        print("PASS: Empty queue loads correctly.")

        # Test 2: Add a failed review.
        review_id = enqueue_failed_review(
            "Test user message.",
            "Test Gemini reply.",
            error="Simulated failure."
        )

        queue = load_failed_reviews()

        assert len(queue["reviews"]) == 1

        review = queue["reviews"][0]

        assert review["review_id"] == review_id
        assert review["user_input"] == "Test user message."
        assert review["reply"] == "Test Gemini reply."
        assert review["attempts"] == 0
        assert review["last_attempt"] is None
        assert review["last_error"] == "Simulated failure."

        print("PASS: Failed review added correctly.")

        # Test 3: Queue persists after reloading.
        reloaded_queue = load_failed_reviews()

        assert reloaded_queue == queue

        print("PASS: Queue persists correctly.")

        # Test 4: Invalid queue structure is rejected.
        save_json(
            FAILED_REVIEWS_FILE,
            {"invalid": []}
        )

        try:
            load_failed_reviews()

        except ValueError:
            print(
                "PASS: Invalid queue structure rejected."
            )

        else:
            raise AssertionError(
                "Invalid queue structure was accepted."
            )

        # Test 5: Invalid entry is rejected.
        save_json(
            FAILED_REVIEWS_FILE,
            {
                "reviews": [{
                    "review_id": "test",
                    "timestamp": "test",
                    "user_input": "test",
                    "reply": "test",
                    "attempts": -1,
                    "last_attempt": None,
                    "last_error": None
                }]
            }
        )

        try:
            load_failed_reviews()

        except ValueError:
            print(
                "PASS: Invalid review entry rejected."
            )

        else:
            raise AssertionError(
                "Invalid review entry was accepted."
            )

        print("\nAll failed-review queue tests passed!")

    finally:
        # Restore the real queue filename.
        FAILED_REVIEWS_FILE = original_filename

        # Remove the temporary test file.
        if os.path.exists(test_filename):
            os.remove(test_filename)

        print(
            "Temporary queue test file removed."
        )




# Load shared long-term memory.

memory = shared_memory.load_memory()


# --------------------------------
# LEGACY GEMINI MEMORY MIGRATION
# --------------------------------

legacy_memory_file = "Gemini Memory.json"
migration_marker_file = "Gemini Memory Migration.json"

# Check whether migration has already completed.

if os.path.exists(migration_marker_file):

    print("\nLegacy Gemini migration already completed.")

    with open(
        migration_marker_file,
        "r",
        encoding="utf-8"
    ) as file:

        migration_marker = json.load(file)

    if (
        not isinstance(migration_marker, dict)
        or migration_marker.get("status") != "completed"
        or migration_marker.get("source") != legacy_memory_file
    ):

        raise ValueError(
            "Legacy migration marker is invalid. "
            "Migration stopped to prevent unintended imports."
        )


elif os.path.exists(legacy_memory_file):

    print("\nChecking legacy Gemini memory for migration...")

    with open(
        legacy_memory_file,
        "r",
        encoding="utf-8"
    ) as file:

        legacy_memory = json.load(file)

    # Validate the legacy memory before importing anything.

    shared_memory.validate_memory(legacy_memory)

    # Preserve the exact shared-memory version being merged.

    original_memory = copy.deepcopy(memory)

    updated_memory = copy.deepcopy(memory)

    imported_facts = []

    for category in ("user_facts", "project_facts"):

        for fact in legacy_memory[category]:

            normalized = " ".join(
                fact.casefold().split()
            )

            already_exists = any(
                normalized == " ".join(
                    existing.casefold().split()
                )
                for existing in updated_memory[category]
            )

            if not already_exists:

                updated_memory[category].append(fact)

                imported_facts.append({
                    "category": category,
                    "fact": fact
                })

    # Commit all imported facts as one shared transaction.

    if imported_facts:

        committed = shared_memory.replace_memory(
            updated_memory,
            operation="legacy_gemini_migration",
            model="Gemini",
            changes=imported_facts,
            backup=True,
            expected_memory=original_memory
        )

        if not committed:
            raise RuntimeError(
                "Legacy migration unexpectedly made no changes."
            )

        print(
            "Migrated",
            len(imported_facts),
            "facts into shared memory."
        )

    else:

        print("No new legacy facts needed migration.")

    # Record successful migration.
    # Keep the original legacy file untouched.

    save_json(
        migration_marker_file,
        {
            "status": "completed",
            "source": legacy_memory_file
        }
    )

    print("Legacy migration marked as completed.")


else:

    print("No legacy Gemini memory file found.")


# Refresh memory after migration so Gemini starts with
# the latest version, including any concurrent changes.

memory = shared_memory.load_memory()

print("Gemini is using shared memory.")
print("User facts:", len(memory["user_facts"]))
print("Project facts:", len(memory["project_facts"]))

# Load the previous conversation
try:
    with open("Gemini Chat History.json", "r", encoding="utf-8") as file:
        history = json.load(file)
except FileNotFoundError:
    history = []

# Validate conversation history before using it.

if not isinstance(history, list):
    raise ValueError(
        "Conversation history must be a list."
    )

for message in history:

    if (
        not isinstance(message, dict)
        or message.get("role") not in ("user", "model")
        or not isinstance(message.get("parts"), list)
        or not message["parts"]
    ):
        raise ValueError(
            "Conversation history contains an invalid message."
        )

    for part in message["parts"]:

        if (
            not isinstance(part, dict)
            or not isinstance(part.get("text"), str)
        ):
            raise ValueError(
                "Conversation history contains an invalid text part."
            )
# Load short-term memory
try:
    with open(
        SHORT_TERM_FILE,
        "r",
        encoding="utf-8"
    ) as file:
        short_term_memory = json.load(file)

except FileNotFoundError:
    short_term_memory = {
        "summary": "",
        "summarized_messages": 0
    }


# Validate short-term memory
if (
    not isinstance(short_term_memory, dict)
    or set(short_term_memory.keys()) != {
        "summary",
        "summarized_messages"
    }
    or not isinstance(short_term_memory["summary"], str)
    or type(short_term_memory["summarized_messages"]) is not int
    or short_term_memory["summarized_messages"] < 0
    or short_term_memory["summarized_messages"] > len(history)
    or short_term_memory["summarized_messages"] % 2 != 0
):
    raise ValueError(
        "Short-term memory integrity check failed."
    )


def summarize_conversation(existing_summary, messages):
    prompt = """
You maintain the short-term conversational memory
of an AI assistant.

Your task is to update an existing summary using
the supplied conversation messages.

PRESERVE:
- Important ongoing topics and objectives.
- Decisions and conclusions.
- Project progress and current implementation status.
- Relevant technical details and constraints.
- Unresolved questions and planned next steps.
- Context needed to continue conversations naturally.

RULES:
- Incorporate the existing summary.
- Add important information from the new messages.
- Remove information that is no longer useful.
- Preserve important distinctions and exact details.
- Do not invent information or make assumptions.
- Do not duplicate information unnecessarily.
- Be concise without sacrificing useful context.

Return only the updated summary as plain text.
"""

    request_data = {
        "system_instruction": {
            "parts": [{
                "text": prompt
            }]
        },
        "contents": [{
            "role": "user",
            "parts": [{
                "text": (
                    "EXISTING SUMMARY:\n"
                    + existing_summary
                    + "\n\nNEW CONVERSATION MESSAGES:\n"
                    + json.dumps(
                        messages,
                        indent=4,
                        ensure_ascii=False
                    )
                )
            }]
        }]
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(request_data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": API_KEY
        },
        method="POST"
    )

    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                request,
                timeout=60
            ) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

            summary = (
                result["candidates"][0]
                ["content"]["parts"][0]["text"]
            ).strip()

            if not summary:
                raise ValueError(
                    "Gemini returned an empty summary."
                )

            print("Conversation summary generated.")
            return summary

        except (
            urllib.error.URLError,
            ConnectionError,
            TimeoutError
        ) as error:

            if attempt < 2:
                delay = 5 * (2 ** attempt)

                print(
                    "Summarization connection failed. "
                    "Retrying in",
                    delay,
                    "seconds:",
                    error
                )

                time.sleep(delay)

            else:
                print(
                    "Summarization failed after 3 attempts:",
                    error
                )

        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError
        ) as error:
            print("Summarization failed:", error)
            return None

    return None



def manage_short_term_memory(history):
    global short_term_memory

    summarized_messages = (
        short_term_memory["summarized_messages"]
    )

    # Verify that the summary counter matches the history.
    if summarized_messages > len(history):
        raise ValueError(
            "Short-term memory references messages "
            "that do not exist in conversation history."
        )

    # Determine how much conversation remains unsummarized.
    unsummarized_messages = (
        len(history) - summarized_messages
    )

    exchange_count = unsummarized_messages // 2

    if exchange_count < MAX_ACTIVE_EXCHANGES:
        return True

    print("\n*** MANAGING CONVERSATION HISTORY ***")
    print("Unsummarized exchanges:", exchange_count)

    # Verify that the settings are consistent.
    if (
        MAX_ACTIVE_EXCHANGES - KEEP_ACTIVE_EXCHANGES
        != SUMMARIZE_BATCH_EXCHANGES
    ):
        raise ValueError(
            "Short-term memory settings are inconsistent."
        )

    # Never summarize an incomplete exchange.
    if (
        len(history) % 2 != 0
        or summarized_messages % 2 != 0
    ):
        print("History contains an incomplete exchange.")
        return False

    # Select the oldest five unsummarized exchanges.
    messages_to_summarize = (
        SUMMARIZE_BATCH_EXCHANGES * 2
    )

    messages = history[
        summarized_messages:
        summarized_messages + messages_to_summarize
    ]

    # Generate the updated summary.
    new_summary = summarize_conversation(
        short_term_memory["summary"],
        messages
    )

    if new_summary is None:
        print(
            "History preserved. Summarization unsuccessful."
        )
        return False

    # Prepare the updated memory structure.
    updated_short_term_memory = {
        "summary": new_summary,
        "summarized_messages": (
            summarized_messages + messages_to_summarize
        )
    }

    # Save the summary and counter together.
    try:
        save_json(
            SHORT_TERM_FILE,
            updated_short_term_memory
        )

    except Exception as error:
        print("Short-term memory save failed:", error)
        return False

    # Update in-memory data only after saving succeeds.
    short_term_memory.clear()
    short_term_memory.update(
        updated_short_term_memory
    )

    print("\nShort-term memory updated.")
    print(
        "Messages summarized:",
        messages_to_summarize
    )
    print(
        "Total messages summarized:",
        short_term_memory["summarized_messages"]
    )
    print(
        "Remaining unsummarized exchanges:",
        (
            len(history)
            - short_term_memory["summarized_messages"]
        ) // 2
    )

    return True

def review_memory(
    user_input,
    reply,
    memory,
    queue_review_id=None
):
    # Refresh memory from the shared memory engine.

    latest_memory = shared_memory.load_memory()

    memory.clear()
    memory.update(latest_memory)

    # Preserve the exact version being reviewed.

    original_memory = copy.deepcopy(memory)

    changed = False
    changes = []

    prompt = """
You are the long-term memory manager for an AI assistant.

Review the latest user message and assistant reply.
Compare them carefully with the existing memory.

Your job is to propose changes that improve memory accuracy.

RULES FOR ADDING:
- Add useful, durable facts not already remembered.
- Prioritize stable preferences, goals, interests, and
  important project decisions or progress.
- Do not save trivial details, temporary events, guesses,
  hypotheticals, or sensitive personal information.

RULES FOR CONCISENESS:
- Write every fact in the fewest words necessary to preserve
  its meaning.
- Remove unnecessary introductions, explanations, qualifiers,
  and conversational wording.
- Prefer direct statements over lengthy descriptions.
- Avoid repeating information already contained in another fact.
- When adding a fact, include only the information that makes
  it useful for future conversations.
- When updating a fact, preserve all important information
  while making its wording as concise as reasonably possible.
- Do not sacrifice accuracy, context, or important distinctions
  merely to shorten a fact.
- Prefer one self-contained fact per distinct subject or concept.
- Do not turn memory entries into paragraphs or narratives.

RULES FOR UPDATING:
- Update a fact only when new information clearly corrects
  or replaces an existing fact about the same subject.
- Use the exact existing fact as old_fact.
- Use new_fact for the corrected or updated version.
- Do not update a fact based on speculation or ambiguity.
- If a version or status changes, update the relevant fact
  instead of keeping contradictory versions.
- An existing fact may be updated solely to improve its
  conciseness, provided its meaning and important details
  remain unchanged.

RULES FOR RETIRING:
- Retire a fact only when it is explicitly false, obsolete,
  or no longer useful for future conversations.
- Use the exact existing fact as fact.
- Do not retire facts merely because they were not mentioned.
- Do not retire an entire project just because one detail
  about it has changed.

IMPORTANT:
- Only propose changes supported by the conversation.
- Never invent an existing fact.
- Never use update or retire unless the target fact exists.
- When uncertain, make no change.
- Prefer keeping a possibly useful fact over deleting it.

Return JSON with exactly these keys:
{
    "add": {
        "user_facts": [
            {
                "fact": "new fact",
                "reason": "why this fact is worth remembering"
            }
        ],
        "project_facts": [
            {
                "fact": "new fact",
                "reason": "why this fact is worth remembering"
            }
        ]
    },
    "update": [
        {
            "category": "user_facts",
            "old_fact": "exact existing fact",
            "new_fact": "corrected fact",
            "reason": "why this change is necessary"
        }
    ],
    "retire": [
        {
            "category": "project_facts",
            "fact": "exact existing fact",
            "reason": "why this fact should be retired"
        }
    ]
}

All lists may be empty.
Every change must include a concise reason supported
by the conversation.
Do not invent reasons or infer unsupported motivations.
Each added fact must be an object containing fact and reason.
Each update and retire entry must follow the structures above.
Categories must be user_facts or project_facts.
"""

    review_data = {
        "system_instruction": {
            "parts": [{
                "text": prompt
            }]
        },
        "contents": [{
            "role": "user",
            "parts": [{
                "text": (
                    "Existing memory:\n"
                    + json.dumps(memory, indent=4)
                    + "\n\nUser's latest message:\n"
                    + user_input
                    + "\n\nGemini's reply:\n"
                    + reply
                )
            }]
        }],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }

    review_request = urllib.request.Request(
        url,
        data=json.dumps(review_data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": API_KEY
        },
        method="POST"
    )

    # Record review outcomes in the shared audit log.

    def record_review_event(status, review_changes=None, error=None):

        audit_changes = copy.deepcopy(
            review_changes if review_changes is not None else []
        )

        audit_changes.append({
            "record_type": "review_metadata",
            "queue_review_id": queue_review_id,
            "result": status
        })

        shared_memory.audit_event(
            operation="memory_review",
            model="Gemini",
            changes=audit_changes,
            status=status,
            error=repr(error) if error is not None else None
        )

    try:

        # Retry the memory-review request if the connection drops.

        result = None

        for attempt in range(3):

            try:

                with urllib.request.urlopen(
                    review_request,
                    timeout=30
                ) as response:

                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                break

            except (
                urllib.error.URLError,
                ConnectionError,
                TimeoutError
            ) as error:

                if attempt < 2:

                    delay = 5 * (2 ** attempt)

                    print(
                        "Memory review connection failed. "
                        "Retrying in",
                        delay,
                        "seconds:",
                        error
                    )

                    time.sleep(delay)

                else:

                    print(
                        "Memory review failed after 3 attempts:",
                        error
                    )

                    try:
                        record_review_event(
                            "failed",
                            error=error
                        )

                    except Exception as audit_error:

                        print(
                            "WARNING: Could not record API failure:",
                            audit_error
                        )

                    return False

        if result is None:
            raise ValueError(
                "Gemini did not return a review result."
            )

        review_text = (
            result["candidates"][0]["content"]["parts"][0]["text"]
        )


        # Parse and strictly validate the entire response
        # before applying any proposed memory changes.

        proposed = json.loads(review_text)

        if (
            not isinstance(proposed, dict)
            or set(proposed.keys())
            != {"add", "update", "retire"}
        ):

            raise ValueError(
                "Memory response must contain exactly "
                "add, update, and retire."
            )

        additions = proposed["add"]
        updates = proposed["update"]
        retirements = proposed["retire"]

        # Validate additions structure.

        if (
            not isinstance(additions, dict)
            or set(additions.keys())
            != {"user_facts", "project_facts"}
        ):

            raise ValueError(
                "Invalid additions structure."
            )

        # Validate update and retirement lists.

        if not isinstance(updates, list):

            raise ValueError(
                "'update' must be a list."
            )

        if not isinstance(retirements, list):

            raise ValueError(
                "'retire' must be a list."
            )

        # Validate every addition.

        for category in ("user_facts", "project_facts"):

            facts = additions[category]

            if not isinstance(facts, list):

                raise ValueError(
                    "Invalid additions for " + category
                )

            for item in facts:

                if (
                    not isinstance(item, dict)
                    or set(item.keys())
                    != {"fact", "reason"}
                ):

                    raise ValueError(
                        "Malformed memory addition."
                    )

                if (
                    not isinstance(item["fact"], str)
                    or not item["fact"].strip()
                    or not isinstance(item["reason"], str)
                    or not item["reason"].strip()
                ):

                    raise ValueError(
                        "Memory addition contains invalid text."
                    )

        # Validate every update.

        for item in updates:

            if (
                not isinstance(item, dict)
                or set(item.keys())
                != {
                    "category",
                    "old_fact",
                    "new_fact",
                    "reason"
                }
            ):

                raise ValueError(
                    "Malformed memory update."
                )

            if item["category"] not in (
                "user_facts",
                "project_facts"
            ):

                raise ValueError(
                    "Memory update has an invalid category."
                )

            if (
                not isinstance(item["old_fact"], str)
                or not item["old_fact"].strip()
                or not isinstance(item["new_fact"], str)
                or not item["new_fact"].strip()
                or not isinstance(item["reason"], str)
                or not item["reason"].strip()
            ):

                raise ValueError(
                    "Memory update contains invalid text."
                )

            if item["old_fact"] not in original_memory[
                item["category"]
            ]:

                raise ValueError(
                    "Memory update references a nonexistent fact."
                )

        # Validate every retirement.

        for item in retirements:

            if (
                not isinstance(item, dict)
                or set(item.keys())
                != {
                    "category",
                    "fact",
                    "reason"
                }
            ):

                raise ValueError(
                    "Malformed memory retirement."
                )

            if item["category"] not in (
                "user_facts",
                "project_facts"
            ):

                raise ValueError(
                    "Memory retirement has an invalid category."
                )

            if (
                not isinstance(item["fact"], str)
                or not item["fact"].strip()
                or not isinstance(item["reason"], str)
                or not item["reason"].strip()
            ):

                raise ValueError(
                    "Memory retirement contains invalid text."
                )

            if item["fact"] not in original_memory[
                item["category"]
            ]:

                raise ValueError(
                    "Memory retirement references a nonexistent fact."
                )
                

        # Reject multiple operations targeting the same
        # original fact. This prevents conflicting updates,
        # duplicate updates, and update/retirement conflicts.

        targeted_facts = set()

        for item in updates:

            target = (
                item["category"],
                item["old_fact"]
            )

            if target in targeted_facts:

                raise ValueError(
                    "Multiple operations target the same memory fact."
                )

            targeted_facts.add(target)

        for item in retirements:

            target = (
                item["category"],
                item["fact"]
            )

            if target in targeted_facts:

                raise ValueError(
                    "Multiple operations target the same memory fact."
                )

            targeted_facts.add(target)

        print("Gemini memory response passed validation.")

        # 1. Add new facts.

        for category in ("user_facts", "project_facts"):

            facts = additions.get(category, [])

            if not isinstance(facts, list):

                print(
                    "Invalid additions for",
                    category
                )

                continue

            existing = memory[category]

            for item in facts:

                if not isinstance(item, dict):
                    continue

                fact = item.get("fact")
                reason = item.get("reason")

                if not isinstance(fact, str) or not fact.strip():
                    continue

                if not isinstance(reason, str) or not reason.strip():
                    continue

                fact = fact.strip()
                reason = reason.strip()

                normalized_fact = " ".join(
                    fact.casefold().split()
                )

                if not any(
                    normalized_fact == " ".join(
                        old.casefold().split()
                    )
                    for old in existing
                ):

                    existing.append(fact)

                    changes.append({
                        "operation": "add",
                        "category": category,
                        "new_fact": fact,
                        "reason": reason
                    })

                    print("Memory added:", fact)

                    changed = True

        # 2. Update existing facts.

        for item in updates:

            if not isinstance(item, dict):
                continue

            category = item.get("category")
            old_fact = item.get("old_fact")
            new_fact = item.get("new_fact")
            reason = item.get("reason")

            if category not in (
                "user_facts",
                "project_facts"
            ):
                continue

            if not isinstance(old_fact, str):
                continue

            if not isinstance(new_fact, str) or not new_fact.strip():
                continue

            if not isinstance(reason, str) or not reason.strip():
                continue

            existing = memory[category]

            for index, old in enumerate(existing):

                if old == old_fact:

                    new_fact = new_fact.strip()
                    reason = reason.strip()

                    if old != new_fact:

                        existing[index] = new_fact

                        changes.append({
                            "operation": "update",
                            "category": category,
                            "old_fact": old,
                            "new_fact": new_fact,
                            "reason": reason
                        })

                        print(
                            "Memory updated:",
                            old,
                            "->",
                            new_fact
                        )

                        changed = True

                    break

            else:

                print(
                    "Update skipped: exact old fact not found."
                )

        # 3. Retire existing facts.

        for item in retirements:

            if not isinstance(item, dict):
                continue

            category = item.get("category")
            fact = item.get("fact")
            reason = item.get("reason")

            if category not in (
                "user_facts",
                "project_facts"
            ):
                continue

            if not isinstance(fact, str):
                continue

            if not isinstance(reason, str) or not reason.strip():
                continue

            reason = reason.strip()
            existing = memory[category]

            if fact in existing:

                existing.remove(fact)

                changes.append({
                    "operation": "retire",
                    "category": category,
                    "old_fact": fact,
                    "reason": reason
                })

                print("Memory retired:", fact)

                changed = True

            else:

                print(
                    "Retirement skipped: exact fact not found."
                )

        # 4. Commit all changes through the shared engine.

        if changed:

            committed = shared_memory.replace_memory(
                memory,
                operation="memory_review",
                model="Gemini",
                changes=(
                    changes
                    + [{
                        "record_type": "review_metadata",
                        "queue_review_id": queue_review_id,
                        "result": "committed"
                    }]
                ),
                backup=True,
                expected_memory=original_memory
            )

            if not committed:
                raise RuntimeError(
                    "Memory replacement unexpectedly made no changes."
                )

            # Synchronize the caller's memory with committed memory.

            committed_memory = shared_memory.load_memory()

            memory.clear()
            memory.update(committed_memory)

            print("Memory saved.")

            return True

        # 5. Record reviews that produced no valid changes.

        record_review_event("no_changes")

        return True

    except Exception as error:

        # Restore the caller's original memory snapshot.

        memory.clear()
        memory.update(original_memory)

        print("Memory review failed:", error)

        try:

            record_review_event(
                "failed",
                review_changes=changes,
                error=error
            )

        except Exception as audit_error:

            print(
                "WARNING: Could not record memory review failure:",
                audit_error
            )

        return False
        


def was_review_completed(review_id):

    try:

        # Read the shared audit log while holding its file lock.

        with shared_memory.memory_lock():

            records, issues = (
                shared_memory._read_jsonl_unlocked(
                    shared_memory.AUDIT_FILE
                )
            )

        # Do not trust an audit log with integrity problems.

        if issues:
            print(
                "Could not safely inspect shared audit log:",
                issues
            )
            return False

        # Look for a successful review associated with this queue ID.

        for record in records:

            if record.get("operation") != "memory_review":
                continue

            status = record.get("status")

            if status not in ("completed", "no_changes"):
                continue

            changes = record.get("changes", [])

            if not isinstance(changes, list):
                continue

            for change in changes:

                if not isinstance(change, dict):
                    continue

                if (
                    change.get("record_type")
                    != "review_metadata"
                ):
                    continue

                if change.get("queue_review_id") != review_id:
                    continue

                result = change.get("result")

                if (
                    status == "completed"
                    and result == "committed"
                ):
                    return True

                if (
                    status == "no_changes"
                    and result == "no_changes"
                ):
                    return True

    except Exception as error:

        print(
            "Could not inspect shared memory audit log:",
            error
        )

    return False

def retry_failed_reviews(memory):
    print("\n*** PROCESSING FAILED MEMORY REVIEWS ***\n")

    try:
        queue = load_failed_reviews()

    except Exception as error:
        print(
            "Could not load failed-review queue:",
            error
        )
        return

    if not queue["reviews"]:
        print("No failed reviews are pending.")
        return

    pending_ids = [
        review["review_id"]
        for review in queue["reviews"]
    ]

    print(
        "Pending reviews:",
        len(pending_ids)
    )

    successful = 0
    failed = 0

    for review_id in pending_ids:

        # Reload the queue before processing each item.
        try:
            queue = load_failed_reviews()

        except Exception as error:
            print(
                "Queue reload failed:",
                error
            )
            break

        # Find the current entry.
        review = next(
            (
                item
                for item in queue["reviews"]
                if item["review_id"] == review_id
            ),
            None
        )

        # The item may already have been removed.
        if review is None:
            continue

        # Recover if the review succeeded previously,
        # but queue removal was interrupted.
        if was_review_completed(review_id):

            print(
                "Review was already completed according "
                "to the audit log. Recovering queue entry."
            )

            queue["reviews"] = [
                item
                for item in queue["reviews"]
                if item["review_id"] != review_id
            ]

            try:
                save_failed_reviews(queue)

                successful += 1

                print(
                    "Previously completed review removed "
                    "from queue."
                )

            except Exception as error:
                print(
                    "Could not remove recovered review:",
                    error
                )

                break

            continue

        print("\nRetrying review:", review_id)

        # Record the attempt before making the API request.
        review["attempts"] += 1

        review["last_attempt"] = datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds")

        review["last_error"] = None

        try:
            save_failed_reviews(queue)

        except Exception as error:
            print(
                "Could not save retry attempt:",
                error
            )
            print(
                "Review was not attempted."
            )
            break

        # Retry the original memory review.
        try:
            review_success = review_memory(
                review["user_input"],
                review["reply"],
                memory,
                queue_review_id=review_id
            )

        except Exception as error:
            review_success = False

            print(
                "Unexpected review error:",
                error
            )

        # Remove the item only after successful review.
        if review_success:

            try:
                queue = load_failed_reviews()

                queue["reviews"] = [
                    item
                    for item in queue["reviews"]
                    if item["review_id"] != review_id
                ]

                save_failed_reviews(queue)

                successful += 1

                print(
                    "Queued review successfully processed "
                    "and removed."
                )

            except Exception as error:
                print(
                    "WARNING: Review succeeded, but queue "
                    "removal failed:",
                    error
                )

                print(
                    "The review may be retried again later."
                )

        else:
            # Keep the review for another retry.
            try:
                queue = load_failed_reviews()

                for item in queue["reviews"]:
                    if item["review_id"] == review_id:
                        item["last_error"] = (
                            "Retry failed. See memory audit log."
                        )
                        break

                save_failed_reviews(queue)

            except Exception as error:
                print(
                    "WARNING: Could not update failed "
                    "review entry:",
                    error
                )

            failed += 1

            print(
                "Review remains in the queue."
            )

    print("\n*** FAILED REVIEW PROCESSING COMPLETE ***")
    print("Successfully processed:", successful)
    print("Still pending:", failed)
        

def cleanup_memory(memory):

    print("\n*** STARTING AUTOMATIC MEMORY CLEANUP ***\n")

    # Refresh memory from the shared memory engine.

    latest_memory = shared_memory.load_memory()

    memory.clear()
    memory.update(latest_memory)

    # Preserve the exact version being reviewed.

    original_memory = copy.deepcopy(memory)

    prompt = """
You are the maintenance manager for an AI assistant's
long-term memory.

Your task is to improve the organization, accuracy,
and efficiency of the existing memory.

You are NOT collecting new information.

Your job is to return a cleaned-up version of the
entire existing memory.

CLEANUP RULES:

1. CONSOLIDATE
- Combine facts that communicate overlapping information.
- Remove redundant information.
- Preserve distinct details when combining facts.
- Do not combine unrelated subjects.

2. SHORTEN
- Rewrite unnecessarily wordy facts more concisely.
- Remove conversational wording and unnecessary explanations.
- Preserve important names, dates, locations, numbers,
  preferences, and distinctions.
- Every fact should communicate its information efficiently.

3. RETIRE
- Remove facts that are genuinely obsolete or redundant.
- Remove information that is no longer useful.
- Do not remove potentially useful information simply
  because it is old or has not recently been mentioned.

4. PRESERVE
- Do not invent, infer, or introduce new information.
- Do not change the meaning of existing facts.
- Do not discard important details during consolidation.
- Preserve project decisions, progress, and constraints.
- Keep unrelated facts separate.
- Keep facts in their appropriate categories.

5. OUTPUT
- Return the COMPLETE cleaned-up memory.
- Include both user_facts and project_facts.
- Every fact must be a concise, self-contained string.
- Do not include explanations, commentary, or change logs.
- Return valid JSON only.

6. SEMANTIC ACCURACY
- Preserve the exact meaning of every existing fact.
- Never turn an observation about behavior into a
  preference, opinion, intention, or personal trait.
- Never infer likes, dislikes, beliefs, or motivations
  from actions, habits, or frequency of behavior.
- Preserve distinctions between rarely, sometimes,
  frequently, and always.
- Preserve distinctions between preferences, goals,
  constraints, experiences, and factual circumstances.
- Do not strengthen or weaken claims.
- Do not introduce interpretations that were not
  explicitly supported by the original memory.
- When combining facts, ensure every original detail
  remains accurate in the combined statement.
- If a fact cannot be shortened without changing its
  meaning, leave it unchanged.

The output must have exactly this structure:

{
    "user_facts": [],
    "project_facts": []
}

You are performing maintenance, not rewriting the
assistant's knowledge of the user.
When uncertain, preserve the existing information.
"""

    cleanup_data = {
        "system_instruction": {
            "parts": [{
                "text": prompt
            }]
        },
        "contents": [{
            "role": "user",
            "parts": [{
                "text": (
                    "Existing memory to clean:\n"
                    + json.dumps(memory, indent=4)
                )
            }]
        }],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }

    cleanup_request = urllib.request.Request(
        url,
        data=json.dumps(cleanup_data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": API_KEY
        },
        method="POST"
    )

    # Record cleanup outcomes in the shared audit log.

    def record_cleanup_event(status, error=None):

        shared_memory.audit_event(
            operation="automatic_cleanup",
            model="Gemini",
            changes=[{
                "record_type": "cleanup_metadata",
                "result": status,
                "error": (
                    repr(error)
                    if error is not None
                    else None
                )
            }],
            status=status,
            error=repr(error) if error is not None else None
        )

    try:

        # Retry the cleanup request if the connection fails.

        result = None

        for attempt in range(3):

            try:

                with urllib.request.urlopen(
                    cleanup_request,
                    timeout=60
                ) as response:

                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                break

            except (
                urllib.error.URLError,
                ConnectionError,
                TimeoutError
            ) as error:

                if attempt < 2:

                    delay = 5 * (2 ** attempt)

                    print(
                        "Memory cleanup connection failed. "
                        "Retrying in",
                        delay,
                        "seconds:",
                        error
                    )

                    time.sleep(delay)

                else:

                    print(
                        "Memory cleanup failed after 3 attempts:",
                        error
                    )

                    try:
                        record_cleanup_event(
                            "failed",
                            error
                        )

                    except Exception as audit_error:

                        print(
                            "WARNING: Could not record cleanup failure:",
                            audit_error
                        )

                    return False

        if result is None:
            raise ValueError(
                "Gemini did not return a cleanup result."
            )

        # Extract Gemini's proposed memory.

        cleanup_text = (
            result["candidates"][0]["content"]["parts"][0]["text"]
        )

        proposed_memory = json.loads(cleanup_text)

        # Validate the proposed memory using the shared engine.

        shared_memory.validate_memory(proposed_memory)

        # Count facts before and after cleanup.

        original_count = sum(
            len(original_memory[category])
            for category in (
                "user_facts",
                "project_facts"
            )
        )

        proposed_count = sum(
            len(proposed_memory[category])
            for category in (
                "user_facts",
                "project_facts"
            )
        )

        # Reject unexpectedly large reductions.

        if (
            original_count > 0
            and proposed_count < original_count * 0.4
        ):

            raise ValueError(
                "Cleanup rejected: more than 60% of "
                "existing facts would be removed."
            )

        # Check whether anything actually changed.

        if proposed_memory == original_memory:

            print("Memory cleanup completed.")
            print("No changes were necessary.")

            record_cleanup_event("no_changes")

            return True

        # Require an independent accuracy audit.

        if not audit_memory(
            original_memory,
            proposed_memory
        ):

            print("Memory cleanup rejected by audit.")

            record_cleanup_event("rejected")

            return False

        # Preserve the before-and-after versions in the
        # shared transaction record.

        cleanup_changes = [{
            "operation": "cleanup",
            "before": copy.deepcopy(original_memory),
            "after": copy.deepcopy(proposed_memory),
            "original_fact_count": original_count,
            "proposed_fact_count": proposed_count
        }]

        # Commit the entire cleanup as one shared transaction.
        # Reject the replacement if another AI changed memory
        # while Gemini was generating or auditing its proposal.

        committed = shared_memory.replace_memory(
            proposed_memory,
            operation="automatic_cleanup",
            model="Gemini",
            changes=cleanup_changes,
            backup=True,
            expected_memory=original_memory
        )

        if not committed:

            raise RuntimeError(
                "Cleanup unexpectedly produced no memory changes."
            )

        # Synchronize the caller's memory with committed memory.

        committed_memory = shared_memory.load_memory()

        memory.clear()
        memory.update(committed_memory)

        print("\nMemory cleanup completed successfully.")
        print("Facts before cleanup:", original_count)
        print("Facts after cleanup:", proposed_count)
        print("Facts removed:", original_count - proposed_count)
        print("Memory saved with backup.")

        return True

    except Exception as error:

        # Restore the caller's original memory snapshot.

        memory.clear()
        memory.update(original_memory)

        print("\nMemory cleanup failed:", error)
        print("Original in-memory data was preserved.")

        try:

            record_cleanup_event(
                "failed",
                error
            )

        except Exception as audit_error:

            print(
                "WARNING: Could not record cleanup failure:",
                audit_error
            )

        return False
        
def audit_memory(original_memory, proposed_memory):
    print("\n*** STARTING MEMORY ACCURACY AUDIT ***\n")

    prompt = """
You are an independent accuracy auditor for an AI
assistant's long-term memory system.

Your task is to compare an ORIGINAL MEMORY against
a PROPOSED CLEANED MEMORY.

You must determine whether the proposed memory preserves
the meaningful information contained in the original.

You are an auditor, NOT an editor.
Do not rewrite or repair either memory.

AUDIT FOR THE FOLLOWING PROBLEMS:

1. LOST INFORMATION
- Identify important facts that disappeared.
- Check whether details were lost during consolidation.
- Pay particular attention to names, dates, locations,
  numbers, relationships, preferences, goals, and
  project decisions.
- Do not flag harmless removal of genuinely redundant facts.

2. CHANGED MEANING
- Identify facts whose meaning has changed.
- Distinguish observations from preferences and opinions.
- Distinguish behavior from intention or motivation.
- Preserve distinctions such as rarely, sometimes,
  frequently, and always.
- Do not turn a lack of information into a negative claim.
- Do not strengthen or weaken the original claims.

3. UNSUPPORTED INFORMATION
- Identify claims that were not supported by the
  original memory.
- Do not accept plausible assumptions as established facts.
- Check for invented preferences, beliefs, relationships,
  accomplishments, or personal characteristics.

4. CONTRADICTIONS
- Identify statements that conflict with the original.
- Check for outdated project status or reversed timelines.
- Ensure completed work is not described as merely planned.
- Ensure planned work is not described as completed.

5. CATEGORY ERRORS
- Check that user facts remain in user_facts.
- Check that project facts remain in project_facts.
- Flag meaningful information placed in the wrong category.

6. CONSOLIDATION ACCURACY
- Consolidated facts are acceptable when all original
  information remains accurate.
- Multiple facts may become one fact.
- A fact may be shortened substantially.
- Do not flag a change merely because the wording differs.
- Do not demand that every original fact remain separate.

IMPORTANT AUDITING RULES:

- Judge meaning, not matching words.
- Only report substantive problems.
- Do not invent problems to appear thorough.
- Do not flag harmless stylistic changes.
- When uncertain whether important information was
  preserved, report the uncertainty as an issue.
- Be especially careful with personal preferences
  and family relationships.
- The original memory is the authoritative source.
- The proposed memory must not introduce new information.

APPROVAL:

Approve only when the proposed memory preserves all
important information without meaningful distortion,
unsupported additions, or contradictions.

If any substantive problem exists, reject the proposal.

Return JSON with exactly these keys:

{
    "approved": true,
    "issues": [
        {
            "type": "lost_information",
            "explanation": "Description of the problem."
        }
    ]
}

The approved field must be a boolean.
The issues field must be a list.
Valid issue types are:
- lost_information
- changed_meaning
- unsupported_information
- contradiction
- category_error
- uncertain

If the memory passes, return:
{
    "approved": true,
    "issues": []
}

If the memory fails, return:
{
    "approved": false,
    "issues": [...]
}

Return valid JSON only.
"""

    audit_data = {
        "system_instruction": {
            "parts": [{
                "text": prompt
            }]
        },
        "contents": [{
            "role": "user",
            "parts": [{
                "text": (
                    "ORIGINAL MEMORY:\n"
                    + json.dumps(
                        original_memory,
                        indent=4,
                        ensure_ascii=False
                    )
                    + "\n\nPROPOSED CLEANED MEMORY:\n"
                    + json.dumps(
                        proposed_memory,
                        indent=4,
                        ensure_ascii=False
                    )
                )
            }]
        }],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }

    audit_request = urllib.request.Request(
        url,
        data=json.dumps(audit_data).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": API_KEY
        },
        method="POST"
    )

    try:
        # Retry the audit request if the connection fails.
        for attempt in range(3):
            try:
                with urllib.request.urlopen(
                    audit_request,
                    timeout=60
                ) as response:
                    result = json.loads(
                        response.read().decode("utf-8")
                    )

                break

            except (
                urllib.error.URLError,
                ConnectionError,
                TimeoutError
            ) as error:

                if attempt < 2:
                    delay = 5 * (2 ** attempt)

                    print(
                        "Memory audit connection failed. "
                        "Retrying in",
                        delay,
                        "seconds:",
                        error
                    )

                    time.sleep(delay)

                else:
                    print(
                        "Memory audit failed after 3 attempts:",
                        error
                    )
                    return False

        # Extract the auditor's response.
        audit_text = (
            result["candidates"][0]["content"]["parts"][0]["text"]
        )

        audit = json.loads(audit_text)

        # Validate the audit response structure.
        if not isinstance(audit, dict):
            raise ValueError(
                "Audit response is not a dictionary."
            )

        if set(audit.keys()) != {"approved", "issues"}:
            raise ValueError(
                "Audit response contains missing or unexpected keys."
            )

        if not isinstance(audit["approved"], bool):
            raise ValueError(
                "Audit approval must be a boolean."
            )

        if not isinstance(audit["issues"], list):
            raise ValueError(
                "Audit issues must be a list."
            )

        # Validate individual audit issues.
        valid_issue_types = {
            "lost_information",
            "changed_meaning",
            "unsupported_information",
            "contradiction",
            "category_error",
            "uncertain"
        }

        for issue in audit["issues"]:
            if not isinstance(issue, dict):
                raise ValueError(
                    "Invalid audit issue structure."
                )

            if set(issue.keys()) != {"type", "explanation"}:
                raise ValueError(
                    "Audit issue contains unexpected fields."
                )

            if issue["type"] not in valid_issue_types:
                raise ValueError(
                    "Invalid audit issue type."
                )

            if (
                not isinstance(issue["explanation"], str)
                or not issue["explanation"].strip()
            ):
                raise ValueError(
                    "Audit issue has no valid explanation."
                )

        # Reject contradictory audit results.
        if audit["approved"] and audit["issues"]:
            raise ValueError(
                "Auditor approved memory despite reporting issues."
            )

        if not audit["approved"]:
            if not audit["issues"]:
                raise ValueError(
                    "Auditor rejected memory without explaining why."
                )

            print("\nMEMORY AUDIT REJECTED.")

            for issue in audit["issues"]:
                print(
                    "\nProblem:",
                    issue["type"]
                )
                print(
                    "Details:",
                    issue["explanation"]
                )

            return False

        print("Memory accuracy audit passed.")
        print("No substantive problems identified.")

        return True

    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        ConnectionError,
        TimeoutError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        OSError
    ) as error:

        print("\nMemory accuracy audit failed:", error)
        print("Cleanup will not be saved.")

        return False
        
cleanup_memory(memory)
retry_failed_reviews(memory)

while True:
    user_input = input("You: ")
    # Add your message to the conversation
    history.append({
        "role": "user",
        "parts": [
            {"text": user_input}
        ]
    })
    
    # Save the conversation
    save_json("Gemini Chat History.json", history)

    # Refresh long-term memory from the shared engine.
    latest_memory = shared_memory.load_memory()

    memory.clear()
    memory.update(latest_memory)

    # Send the entire conversation
    data = {
        "system_instruction": {
            "parts": [
                {
                    "text": (
                        "You are Gemini, an AI assistant. "
                        
                        "Here is your persistent long-term memory:\n"

                        + json.dumps(memory, indent=4)

                        + "\n\nHere is your short-term conversational memory:\n"

                        + short_term_memory["summary"]

                        + "\n\nUse both memory systems when relevant. "

                        "Long-term memory contains persistent facts. "

                        "Short-term memory contains recent conversational context. "

                        "Do not assume that missing information is true."
                    )
                }
            ]
        },
        "contents": history[
            short_term_memory["summarized_messages"]:
        ]
    }


    # Retry the Gemini API request a maximum of three times.

    reply = None
    last_error = None

    for attempt in range(3):

        request = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": API_KEY
            },
            method="POST"
        )

        try:

            with urllib.request.urlopen(
                request,
                timeout=60
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            # Validate the response before using it.

            if (
                not isinstance(result, dict)
                or not isinstance(result.get("candidates"), list)
                or not result["candidates"]
            ):
                raise ValueError(
                    "Gemini returned no usable candidates."
                )

            candidate = result["candidates"][0]

            if not isinstance(candidate, dict):
                raise ValueError(
                    "Gemini returned an invalid candidate."
                )

            content = candidate.get("content")

            if not isinstance(content, dict):
                raise ValueError(
                    "Gemini returned no response content."
                )

            parts = content.get("parts")

            if not isinstance(parts, list) or not parts:
                raise ValueError(
                    "Gemini returned no response text."
                )

            first_part = parts[0]

            if not isinstance(first_part, dict):
                raise ValueError(
                    "Gemini returned an invalid response part."
                )

            reply = first_part.get("text")

            if not isinstance(reply, str) or not reply.strip():
                raise ValueError(
                    "Gemini returned empty or invalid response text."
                )

            print(
                "Finish reason:",
                candidate.get("finishReason")
            )

            print("Gemini:", reply)

            break

        except urllib.error.HTTPError as error:

            last_error = error

            if error.code in (429, 500, 502, 503, 504):

                if attempt < 2:

                    delay = 2 * (2 ** attempt)

                    print(
                        "Temporary Gemini server error:",
                        error.code,
                        "- retrying in",
                        delay,
                        "seconds."
                    )

                    time.sleep(delay)

                else:

                    print(
                        "Gemini request failed after 3 attempts:",
                        error.code
                    )

            else:

                print(
                    "Non-retryable HTTP error:",
                    error.code
                )

                break

        except (
            urllib.error.URLError,
            ConnectionError,
            TimeoutError,
            OSError
        ) as error:

            last_error = error

            if attempt < 2:

                delay = 2 * (2 ** attempt)

                print(
                    "Connection failed. Retrying in",
                    delay,
                    "seconds:",
                    error
                )

                time.sleep(delay)

            else:

                print(
                    "Gemini connection failed after 3 attempts:",
                    error
                )

        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            UnicodeError
        ) as error:

            last_error = error

            print(
                "Gemini returned an invalid response:",
                error
            )

            break

    # If no usable response was received, remove the
    # unanswered user message from conversation history.

    if reply is None:

        print(
            "The message was not answered. "
            "You can try sending it again."
        )

        if history and history[-1].get("role") == "user":

            history.pop()

        try:

            save_json(
                "Gemini Chat History.json",
                history
            )

        except Exception as save_error:

            print(
                "WARNING: Could not save corrected history:",
                save_error
            )

        continue

    # Add Gemini's response to the conversation.

    history.append({
        "role": "model",
        "parts": [
            {"text": reply}
        ]
    })

    # Save the completed conversation.

    try:

        save_json(
            "Gemini Chat History.json",
            history
        )

    except Exception as save_error:

        print(
            "WARNING: Could not save completed conversation:",
            save_error
        )

    # Review the latest exchange for long-term memories.

    review_success = review_memory(
        user_input,
        reply,
        memory
    )

    # Queue failed reviews for later retry.

    if not review_success:

        try:

            enqueue_failed_review(
                user_input,
                reply
            )

        except Exception as queue_error:

            print(
                "WARNING: Failed review could not "
                "be added to the queue:",
                queue_error
            )

    # Update short-term conversational memory.

    try:

        manage_short_term_memory(history)

    except Exception as memory_error:

        print(
            "WARNING: Short-term memory update failed:",
            memory_error
        )
