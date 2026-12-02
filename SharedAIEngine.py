import os
import json
import shutil
import filecmp
import copy
import uuid

from contextlib import contextmanager
from datetime import datetime, timezone

# Shared file settings
MEMORY_FILE = "Shared AI Memory.json"
LOCK_FILE = "Shared AI Memory.lock"
AUDIT_FILE = "Shared AI Memory Audit.jsonl"
TRANSACTION_FILE = "Shared AI Memory Transactions.jsonl"
BACKUP_FOLDER = "Shared AI Backups"
MAX_MEMORY_BACKUPS = 10

# Expected memory structure

MEMORY_CATEGORIES = {
    "user_facts",
    "project_facts"
}


@contextmanager
def memory_lock():

    lock_file = open(
        LOCK_FILE,
        "a+b"
    )

    try:

        if os.name == "nt":

            # Windows locking.

            import msvcrt

            lock_file.seek(
                0,
                os.SEEK_END
            )

            if lock_file.tell() == 0:

                lock_file.write(b"\0")
                lock_file.flush()

            lock_file.seek(0)

            msvcrt.locking(
                lock_file.fileno(),
                msvcrt.LK_LOCK,
                1
            )

            try:
                yield

            finally:

                lock_file.seek(0)

                msvcrt.locking(
                    lock_file.fileno(),
                    msvcrt.LK_UNLCK,
                    1
                )

        else:

            # macOS, Linux, and Pythonista locking.

            import fcntl

            fcntl.flock(
                lock_file.fileno(),
                fcntl.LOCK_EX
            )

            try:
                yield

            finally:

                fcntl.flock(
                    lock_file.fileno(),
                    fcntl.LOCK_UN
                )

    finally:

        lock_file.close()


def validate_memory(memory):

    if not isinstance(memory, dict):
        raise ValueError(
            "Memory must be a dictionary."
        )

    if set(memory.keys()) != MEMORY_CATEGORIES:
        raise ValueError(
            "Memory contains missing or unexpected categories."
        )

    # Use one shared set to detect duplicates
    # across both memory categories.

    seen = set()

    for category in MEMORY_CATEGORIES:

        facts = memory[category]

        if not isinstance(facts, list):
            raise ValueError(
                category + " must contain a list."
            )

        for index, fact in enumerate(facts):

            if not isinstance(fact, str):
                raise ValueError(
                    category + " entry "
                    + str(index)
                    + " is not a string."
                )

            if not fact.strip():
                raise ValueError(
                    category + " contains an empty fact."
                )

            if fact.isdigit():
                raise ValueError(
                    category
                    + " contains a numeric-only fact."
                )

            normalized = " ".join(
                fact.casefold().split()
            )

            if normalized in seen:
                raise ValueError(
                    "Memory contains a duplicate fact: "
                    + fact
                )

            seen.add(normalized)

    return True


def create_backup(filename):

    if not os.path.exists(filename):
        return None

    os.makedirs(
        BACKUP_FOLDER,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d-%H%M%S-%f"
    )

    backup_name = (
        "Shared AI Memory-"
        + timestamp
        + ".json"
    )

    backup_path = os.path.join(
        BACKUP_FOLDER,
        backup_name
    )

    shutil.copy2(
        filename,
        backup_path
    )

    if not filecmp.cmp(
        filename,
        backup_path,
        shallow=False
    ):

        os.remove(backup_path)

        raise ValueError(
            "Backup verification failed!"
        )

    clean_old_backups()

    return backup_path


def clean_old_backups():

    if not os.path.exists(BACKUP_FOLDER):
        return

    backups = []

    for filename in os.listdir(BACKUP_FOLDER):

        if (
            filename.startswith("Shared AI Memory-")
            and filename.endswith(".json")
        ):

            backups.append(
                os.path.join(
                    BACKUP_FOLDER,
                    filename
                )
            )

    backups.sort(reverse=True)

    for old_backup in backups[MAX_MEMORY_BACKUPS:]:

        os.remove(old_backup)


def _save_memory_unlocked(memory, backup=False):

    validate_memory(memory)

    temp_filename = MEMORY_FILE + ".tmp"

    # Write to temporary file first.

    with open(
        temp_filename,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            memory,
            file,
            indent=4,
            ensure_ascii=False
        )

        file.flush()
        os.fsync(file.fileno())

    # Back up the current memory.

    if backup and os.path.exists(MEMORY_FILE):

        create_backup(MEMORY_FILE)

    # Replace the old file atomically.

    os.replace(
        temp_filename,
        MEMORY_FILE
    )

    # Verify the saved file.

    with open(
        MEMORY_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        saved_memory = json.load(file)

    validate_memory(saved_memory)

    if saved_memory != memory:

        raise ValueError(
            "Saved memory verification failed!"
        )

    return True

def save_memory(memory, backup=False):

    with memory_lock():

        return _save_memory_unlocked(
            memory,
            backup=backup
        )

def _load_memory_unlocked():

    try:

        with open(
            MEMORY_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            memory = json.load(file)

    except FileNotFoundError:

        memory = {
            "user_facts": [],
            "project_facts": []
        }

        _save_memory_unlocked(memory)

    validate_memory(memory)

    return memory
    
def load_memory():

    with memory_lock():

        return _load_memory_unlocked()


def _audit_event_unlocked(
    operation,
    model=None,
    changes=None,
    status="completed",
    error=None,
    transaction_id=None
):

    # Determine the event type before generating an ID.
    # Transaction audits are linked to journal entries.
    # Standalone events are informational audit records.

    if transaction_id is None:
        record_type = "standalone_event"
        transaction_id = str(uuid.uuid4())

    else:
        record_type = "transaction_audit"

    _ensure_jsonl_append_safe_unlocked(AUDIT_FILE)

    record = {
        "record_type": record_type,
        "transaction_id": transaction_id,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds"),
        "operation": operation,
        "model": model,
        "status": status,
        "changes": (
            copy.deepcopy(changes)
            if changes is not None
            else []
        )
    }

    if error is not None:
        record["error"] = str(error)

    with open(
        AUDIT_FILE,
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                record,
                ensure_ascii=False,
                allow_nan=False
            )
            + "\n"
        )

        file.flush()
        os.fsync(file.fileno())

    return record["transaction_id"]

def _transaction_event_unlocked(
    transaction_id,
    operation,
    status,
    model=None,
    changes=None,
    error=None
):

    _ensure_jsonl_append_safe_unlocked(
        TRANSACTION_FILE
    )

    record = {
        "transaction_id": transaction_id,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds"),
        "operation": operation,
        "model": model,
        "status": status,
        "changes": (
            copy.deepcopy(changes)
            if changes is not None
            else []
        )
    }

    if error is not None:
        record["error"] = str(error)

    with open(
        TRANSACTION_FILE,
        "a",
        encoding="utf-8"
    ) as file:

        file.write(
            json.dumps(
                record,
                ensure_ascii=False,
                allow_nan=False
            )
            + "\n"
        )

        file.flush()
        os.fsync(file.fileno())

    return transaction_id

def _read_jsonl_unlocked(filename):

    """
    Read a JSONL file without modifying it.

    Returns:
        records: Successfully parsed dictionary records.
        issues: Problems found while reading the file.

    The caller must already hold memory_lock().
    """

    records = []
    issues = []

    if not os.path.exists(filename):
        return records, issues

    with open(filename, "rb") as file:

        for line_number, raw_line in enumerate(file, start=1):

            # Detect a missing newline terminator.

            has_newline = raw_line.endswith(b"\n")

            if not has_newline:

                issues.append({
                    "filename": filename,
                    "line_number": line_number,
                    "error": "missing_final_newline"
                })

            # Remove the newline characters only.

            line = raw_line

            if line.endswith(b"\n"):
                line = line[:-1]

            if line.endswith(b"\r"):
                line = line[:-1]

            # Preserve the existing behavior of ignoring blank lines.

            if not line.strip():
                continue

            # Decode UTF-8 strictly.

            try:

                decoded_line = line.decode("utf-8")

            except UnicodeDecodeError:

                issues.append({
                    "filename": filename,
                    "line_number": line_number,
                    "error": "invalid_utf8"
                })

                continue

            # Parse this record independently.

            try:

                record = json.loads(decoded_line)

            except json.JSONDecodeError:

                issues.append({
                    "filename": filename,
                    "line_number": line_number,
                    "error": "invalid_json"
                })

                continue

            # JSONL records must be dictionaries.

            if not isinstance(record, dict):

                issues.append({
                    "filename": filename,
                    "line_number": line_number,
                    "error": "record_not_object"
                })

                continue

            records.append(record)

    return records, issues


def _ensure_jsonl_append_safe_unlocked(filename):

    """
    Refuse to append to a JSONL file with integrity issues.

    The caller must already hold memory_lock().
    """

    records, issues = _read_jsonl_unlocked(filename)

    if issues:

        raise ValueError(
            "Cannot append to a JSONL file with "
            "integrity issues: "
            + filename
            + ". Issues: "
            + str(issues)
        )

def audit_event(
    operation,
    model=None,
    changes=None,
    status="completed",
    error=None
):

    with memory_lock():

        return _audit_event_unlocked(
            operation,
            model=model,
            changes=changes,
            status=status,
            error=error
        )




def inspect_incomplete_transactions():

    with memory_lock():

        # Read both logs through the shared JSONL reader.

        journal_records, journal_issues = (
            _read_jsonl_unlocked(TRANSACTION_FILE)
        )

        audit_records, audit_issues = (
            _read_jsonl_unlocked(AUDIT_FILE)
        )

        structural_issues = []

        # Identify audit transactions and check their structure.

        audit_transaction_ids = set()

        for record in audit_records:

            transaction_id = record.get("transaction_id")

            if not transaction_id:

                structural_issues.append({
                    "filename": AUDIT_FILE,
                    "error": "missing_transaction_id"
                })

                continue

            audit_transaction_ids.add(transaction_id)

        # Group journal records by transaction.

        transactions = {}

        for record in journal_records:

            transaction_id = record.get("transaction_id")

            if not transaction_id:

                structural_issues.append({
                    "filename": TRANSACTION_FILE,
                    "error": "missing_transaction_id"
                })

                continue

            transactions.setdefault(
                transaction_id,
                []
            ).append(record)

        # Identify incomplete transactions.

        incomplete = []

        for transaction_id, records in transactions.items():

            statuses = [
                record.get("status")
                for record in records
            ]

            if "started" not in statuses:
                continue

            has_completed = "completed" in statuses
            has_interrupted = "interrupted" in statuses
            has_audit = (
                transaction_id in audit_transaction_ids
            )

            problems = []

            if not has_completed:
                problems.append("missing_journal_completion")

            if has_interrupted:
                problems.append("interrupted_status")

            if not has_audit:
                problems.append("missing_audit_record")

            if problems:

                started_record = next(
                    record
                    for record in records
                    if record.get("status") == "started"
                )

                incomplete.append({
                    "transaction_id": transaction_id,
                    "operation": started_record.get("operation"),
                    "model": started_record.get("model"),
                    "statuses": statuses,
                    "audit_record_found": has_audit,
                    "problems": problems
                })

        # Combine all log integrity issues.

        log_issues = (
            journal_issues
            + audit_issues
            + structural_issues
        )

        return {
            "incomplete_transactions": incomplete,
            "log_issues": log_issues
        }

def _assess_incomplete_transactions_unlocked():

    memory = _load_memory_unlocked()

    # Read both logs through the shared JSONL reader.

    journal_records, journal_issues = (
        _read_jsonl_unlocked(TRANSACTION_FILE)
    )

    audit_record_list, audit_issues = (
        _read_jsonl_unlocked(AUDIT_FILE)
    )

    log_issues = journal_issues + audit_issues
    
    # Check audit records for missing transaction IDs.

    for record in audit_record_list:

        if not record.get("transaction_id"):

            log_issues.append({
                "filename": AUDIT_FILE,
                "error": "missing_transaction_id"
            })

    # Read audit records, grouped by transaction ID.

    audit_records = {}

    for record in audit_record_list:

        transaction_id = record.get(
            "transaction_id"
        )

        if transaction_id:

            audit_records.setdefault(
                transaction_id,
                []
            ).append(record)

    # Detect duplicate audit records for the same transaction.

    for transaction_id, records in audit_records.items():

        if len(records) > 1:

            log_issues.append({
                "filename": AUDIT_FILE,
                "error": "duplicate_audit_transaction",
                "transaction_id": transaction_id,
                "count": len(records)
            })


    # Check audit records against their original journal entries.

    for transaction_id, audit_entries in audit_records.items():

        transaction_entries = []

        # Find the original started journal record.

        for record in journal_records:

            if (
                record.get("transaction_id") == transaction_id
                and record.get("status") == "started"
            ):

                transaction_entries.append(record)

        # Only compare when exactly one original record exists.

        if len(transaction_entries) != 1:
            continue

        started_record = transaction_entries[0]

        for audit_record in audit_entries:

            mismatched_fields = []

            if (
                audit_record.get("operation")
                != started_record.get("operation")
            ):

                mismatched_fields.append("operation")

            if (
                audit_record.get("model")
                != started_record.get("model")
            ):

                mismatched_fields.append("model")

            if (
                audit_record.get("changes", [])
                != started_record.get("changes", [])
            ):

                mismatched_fields.append("changes")

            if mismatched_fields:

                log_issues.append({
                    "filename": AUDIT_FILE,
                    "error": "audit_transaction_mismatch",
                    "transaction_id": transaction_id,
                    "mismatched_fields": mismatched_fields
                })

    # Group journal records by transaction ID.

    transactions = {}

    # Track transaction statuses to detect duplicates.

    transaction_statuses = {}

    for index, record in enumerate(journal_records):

        transaction_id = record.get("transaction_id")

        if not transaction_id:

            log_issues.append({
                "filename": TRANSACTION_FILE,
                "error": "missing_transaction_id"
            })

            continue

        transactions.setdefault(
            transaction_id,
            []
        ).append({
            "index": index,
            "record": record
        })

        # Detect repeated statuses for the same transaction.

        status = record.get("status")

        if status is not None:

            statuses = transaction_statuses.setdefault(
                transaction_id,
                []
            )

            if status in statuses:

                log_issues.append({
                    "filename": TRANSACTION_FILE,
                    "error": "duplicate_transaction_status",
                    "transaction_id": transaction_id,
                    "status": status
                })

            else:

                statuses.append(status)



    # Detect transaction audit records with no corresponding
    # journal records.
    #
    # Standalone audit events are intentionally not journaled.

    for transaction_id, records in audit_records.items():

        if transaction_id not in transactions:

            is_transaction_audit = any(
                record.get("record_type")
                == "transaction_audit"
                for record in records
            )

            if is_transaction_audit:

                log_issues.append({
                    "filename": AUDIT_FILE,
                    "error": "orphan_audit_transaction",
                    "transaction_id": transaction_id
                })

    # Validate transaction lifecycle sequences.

    valid_status_sequences = (
        ["started"],
        ["started", "completed"],
        ["started", "interrupted"]
    )

    for transaction_id, entries in transactions.items():

        statuses = [
            entry["record"].get("status")
            for entry in entries
        ]

        if statuses not in valid_status_sequences:

            log_issues.append({
                "filename": TRANSACTION_FILE,
                "error": "invalid_transaction_status_sequence",
                "transaction_id": transaction_id,
                "statuses": statuses
            })

    # Validate completed journal records against their start records.

    for transaction_id, entries in transactions.items():

        started_records = [
            entry["record"]
            for entry in entries
            if entry["record"].get("status") == "started"
        ]

        completed_records = [
            entry["record"]
            for entry in entries
            if entry["record"].get("status") == "completed"
        ]

        # Only compare when exactly one of each exists.

        if (
            len(started_records) != 1
            or len(completed_records) != 1
        ):
            continue

        started_record = started_records[0]
        completed_record = completed_records[0]

        mismatched_fields = []

        if (
            completed_record.get("operation")
            != started_record.get("operation")
        ):

            mismatched_fields.append("operation")

        if (
            completed_record.get("model")
            != started_record.get("model")
        ):

            mismatched_fields.append("model")

        if (
            completed_record.get("changes", [])
            != started_record.get("changes", [])
        ):

            mismatched_fields.append("changes")

        if mismatched_fields:

            log_issues.append({
                "filename": TRANSACTION_FILE,
                "error": "journal_transaction_mismatch",
                "transaction_id": transaction_id,
                "mismatched_fields": mismatched_fields
            })
    assessments = []

    for transaction_id, entries in transactions.items():

        records = [
            entry["record"]
            for entry in entries
        ]

        statuses = [
            record.get("status")
            for record in records
        ]

        if "started" not in statuses:
            continue

        has_completed = "completed" in statuses
        has_interrupted = "interrupted" in statuses

        started_entry = next(
            entry
            for entry in entries
            if entry["record"].get("status") == "started"
        )

        started_record = started_entry["record"]

        # Verify that exactly one audit record exists
        # and that it matches the original transaction.

        transaction_audit_records = audit_records.get(
            transaction_id,
            []
        )

        matching_audit_records = [
            audit_record
            for audit_record in transaction_audit_records
            if audit_record.get("status") == "completed"
            and audit_record.get("operation")
                == started_record.get("operation")
            and audit_record.get("model")
                == started_record.get("model")
            and audit_record.get("changes", [])
                == started_record.get("changes", [])
        ]

        has_audit = (
            len(transaction_audit_records) == 1
            and len(matching_audit_records) == 1
        )

        # Ignore a transaction only when its journal
        # contains exactly one start followed by exactly
        # one matching completion, with valid audit evidence.

        if (
            statuses == ["started", "completed"]
            and not has_interrupted
            and has_audit
            and records[1].get("operation")
                == started_record.get("operation")
            and records[1].get("model")
                == started_record.get("model")
            and records[1].get("changes", [])
                == started_record.get("changes", [])
        ):
            continue

        changes = started_record.get("changes", [])

        assessment = "ambiguous"

        reason = (
            "Insufficient transaction information."
        )

        # Only assess transactions with one recognizable change.

        if isinstance(changes, list) and len(changes) == 1:

            change = changes[0]

            if isinstance(change, dict):

                category = change.get("category")

                if category in MEMORY_CATEGORIES:

                    operation = started_record.get("operation")

                    if operation == "add":

                        fact = change.get("new_fact")

                        target_facts = {fact} if isinstance(
                            fact,
                            str
                        ) else set()

                    elif operation == "update":

                        old_fact = change.get("old_fact")
                        new_fact = change.get("new_fact")

                        target_facts = {
                            fact for fact in (
                                old_fact,
                                new_fact
                            )
                            if isinstance(fact, str)
                        }

                    elif operation == "retire":

                        fact = change.get("old_fact")

                        target_facts = {fact} if isinstance(
                            fact,
                            str
                        ) else set()

                    else:

                        target_facts = set()


                    # Check whether any later memory transaction
                    # started after this transaction.
                    #
                    # This deliberately blocks recovery even if
                    # the later transaction touched different facts.
                    # Bulk replacements can affect the entire memory.

                    later_activity = False

                    for other_id, other_entries in transactions.items():

                        if other_id == transaction_id:
                            continue

                        for other_entry in other_entries:

                            if (
                                other_entry["index"]
                                <= started_entry["index"]
                            ):
                                continue

                            other_record = other_entry["record"]

                            if (
                                other_record.get("status")
                                == "started"
                            ):

                                later_activity = True
                                break

                        if later_activity:
                            break

                    if later_activity:

                        reason = (
                            "A later memory transaction started afterward."
                        )

                    elif operation == "add" and len(target_facts) == 1:

                        fact = next(iter(target_facts))

                        if fact in memory[category]:

                            assessment = "applied"
                            reason = "Added fact is present."

                        else:

                            assessment = "not_applied"
                            reason = "Added fact is absent."

                    elif (
                        operation == "update"
                        and len(target_facts) == 2
                    ):

                        old_fact = change["old_fact"]
                        new_fact = change["new_fact"]

                        old_present = (
                            old_fact in memory[category]
                        )

                        new_present = (
                            new_fact in memory[category]
                        )

                        if new_present and not old_present:

                            assessment = "applied"
                            reason = "Updated fact is present."

                        elif old_present and not new_present:

                            assessment = "not_applied"
                            reason = (
                                "Original fact is still present."
                            )

                        else:

                            reason = (
                                "Memory contains an ambiguous update state."
                            )

                    elif (
                        operation == "retire"
                        and len(target_facts) == 1
                    ):

                        fact = next(iter(target_facts))

                        if fact not in memory[category]:

                            assessment = "applied"
                            reason = "Retired fact is absent."

                        else:

                            assessment = "not_applied"
                            reason = (
                                "Retired fact is still present."
                            )

        # Determine the bookkeeping condition.

        if (
            assessment == "ambiguous"
            or has_interrupted
            or statuses.count("started") != 1
        ):

            recovery_status = "manual_review"

        elif transaction_audit_records and not has_audit:

            recovery_status = "manual_review"

        elif has_completed and not has_audit:

            recovery_status = "audit_incomplete"

        elif not has_completed and has_audit:

            if assessment == "applied":

                recovery_status = "journal_incomplete"

            else:

                recovery_status = "manual_review"

        elif not has_completed and not has_audit:

            recovery_status = "transaction_incomplete"

        else:

            recovery_status = "manual_review"

        # Recommend a recovery action.
        # This does not perform any repair.

        if recovery_status == "journal_incomplete":

            recovery_action = "reconcile_journal"

        elif recovery_status == "audit_incomplete":

            recovery_action = "review_audit"

        elif recovery_status == "transaction_incomplete":

            recovery_action = "review_retry"

        elif recovery_status == "manual_review":

            recovery_action = "manual_review"

        else:

            recovery_action = "none"

        # Determine whether the proposed action is safe
        # for automatic execution.

        recovery_eligible = False

        eligibility_reason = (
            "This recovery action is not approved "
            "for automatic execution."
        )

        if log_issues:

            eligibility_reason = (
                "Automatic recovery is blocked because "
                "one or more transaction or audit logs "
                "contain integrity issues."
            )

        elif recovery_action == "reconcile_journal":

            if assessment != "applied":

                eligibility_reason = (
                    "The memory change is not confirmed as applied."
                )

            elif statuses != ["started"]:

                eligibility_reason = (
                    "Journal does not contain exactly one "
                    "started record with no other statuses."
                )

            elif not has_audit:

                eligibility_reason = (
                    "Exactly one matching completed audit "
                    "record was not verified."
                )

            else:

                recovery_eligible = True

                eligibility_reason = (
                    "Memory change is applied, journal has "
                    "only a started record, and exactly one "
                    "matching completed audit record exists. "
                    "No later conflicting activity was detected."
                )

        assessments.append({
            "transaction_id": transaction_id,
            "operation": started_record.get("operation"),
            "model": started_record.get("model"),
            "statuses": statuses,
            "audit_record_found": has_audit,
            "memory_assessment": assessment,
            "assessment_reason": reason,
            "recovery_status": recovery_status,
            "recovery_action": recovery_action,
            "recovery_eligible": recovery_eligible,
            "eligibility_reason": eligibility_reason
        })

    return {
        "assessments": assessments,
        "log_issues": log_issues
    }


def assess_incomplete_transactions():

    with memory_lock():

        return _assess_incomplete_transactions_unlocked()



def reconcile_journal(transaction_id):

    if not isinstance(transaction_id, str) or not transaction_id.strip():
        raise ValueError(
            "A valid transaction ID is required."
        )

    with memory_lock():

        # Read both logs through the shared JSONL reader.

        journal_records, journal_issues = (
            _read_jsonl_unlocked(TRANSACTION_FILE)
        )

        audit_records, audit_issues = (
            _read_jsonl_unlocked(AUDIT_FILE)
        )


        log_issues = journal_issues + audit_issues

        # Check that every journal and audit record
        # contains a transaction ID.

        for filename, records in (
            (TRANSACTION_FILE, journal_records),
            (AUDIT_FILE, audit_records)
        ):

            for record in records:

                if not record.get("transaction_id"):

                    log_issues.append({
                        "filename": filename,
                        "error": "missing_transaction_id"
                    })

        # Refuse reconciliation if either log is damaged.

        if log_issues:

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Reconciliation refused because one or "
                    "more transaction or audit logs contain "
                    "integrity issues."
                ),
                "log_issues": log_issues
            }

        # Validate global transaction and audit integrity.

        assessment_result = (
            _assess_incomplete_transactions_unlocked()
        )

        if assessment_result["log_issues"]:

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Reconciliation refused because global "
                    "transaction assessment detected "
                    "integrity issues."
                ),
                "log_issues": assessment_result["log_issues"]
            }

        # Find this transaction in the journal.

        transaction_records = [
            record
            for record in journal_records
            if record.get("transaction_id") == transaction_id
        ]

        if not transaction_records:

            return {
                "transaction_id": transaction_id,
                "status": "not_found",
                "message": "Transaction was not found."
            }

        statuses = [
            record.get("status")
            for record in transaction_records
        ]

        started_records = [
            record
            for record in transaction_records
            if record.get("status") == "started"
        ]

        completed_records = [
            record
            for record in transaction_records
            if record.get("status") == "completed"
        ]

        # Exactly one original start record is required.

        if len(started_records) != 1:

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Transaction does not have exactly "
                    "one started record."
                )
            }

        started_record = started_records[0]

        # Read and verify the matching audit record.

        transaction_audit_records = [
            record
            for record in audit_records
            if record.get("transaction_id") == transaction_id
        ]

        matching_audit_records = [
            record
            for record in transaction_audit_records
            if record.get("status") == "completed"
            and record.get("operation")
                == started_record.get("operation")
            and record.get("model")
                == started_record.get("model")
            and record.get("changes", [])
                == started_record.get("changes", [])
        ]

        has_valid_audit = (
            len(transaction_audit_records) == 1
            and len(matching_audit_records) == 1
        )

        # Handle a transaction that was already completed.

        if completed_records:

            valid_completion = (
                len(completed_records) == 1
                and len(transaction_records) == 2
                and statuses == ["started", "completed"]
                and completed_records[0].get("operation")
                    == started_record.get("operation")
                and completed_records[0].get("model")
                    == started_record.get("model")
                and completed_records[0].get("changes", [])
                    == started_record.get("changes", [])
            )

            if valid_completion and has_valid_audit:

                return {
                    "transaction_id": transaction_id,
                    "status": "already_completed",
                    "message": (
                        "Journal completion already exists "
                        "and has been verified."
                    )
                }

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Existing completion records or audit "
                    "records are inconsistent."
                )
            }

        # No completion exists.
        # Only one started record and no other statuses are allowed.

        if statuses != ["started"]:

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Journal contains unexpected or duplicate "
                    "transaction statuses."
                )
            }

        # Reassess eligibility while the memory lock is held.

        assessment_result = (
            _assess_incomplete_transactions_unlocked()
        )

        # Refuse if the assessment discovers log corruption.

        if assessment_result["log_issues"]:

            return {
                "transaction_id": transaction_id,
                "status": "manual_review",
                "message": (
                    "Reconciliation refused because transaction "
                    "assessment detected log integrity issues."
                ),
                "log_issues": assessment_result["log_issues"]
            }

        assessments = assessment_result["assessments"]

        assessment = next(
            (
                item
                for item in assessments
                if item.get("transaction_id") == transaction_id
            ),
            None
        )

        if assessment is None:

            return {
                "transaction_id": transaction_id,
                "status": "not_eligible",
                "message": (
                    "Transaction could not be confirmed "
                    "as eligible for reconciliation."
                )
            }

        if (
            not assessment.get("recovery_eligible")
            or assessment.get("recovery_action")
                != "reconcile_journal"
        ):

            return {
                "transaction_id": transaction_id,
                "status": "not_eligible",
                "message": assessment.get(
                    "eligibility_reason",
                    "Transaction is not eligible."
                )
            }

        # Append the missing completion record.
        # Preserve the original transaction information.

        _transaction_event_unlocked(
            transaction_id=transaction_id,
            operation=started_record.get("operation"),
            status="completed",
            model=started_record.get("model"),
            changes=started_record.get("changes", [])
        )

        # Read the journal again to verify the repair.

        verified_records, verified_issues = (
            _read_jsonl_unlocked(TRANSACTION_FILE)
        )

        if verified_issues:

            return {
                "transaction_id": transaction_id,
                "status": "verification_failed",
                "message": (
                    "The journal contains integrity issues "
                    "after the repair attempt. Manual review "
                    "is required."
                ),
                "log_issues": verified_issues
            }

        verified_transaction_records = [
            record
            for record in verified_records
            if record.get("transaction_id") == transaction_id
        ]

        verified_statuses = [
            record.get("status")
            for record in verified_transaction_records
        ]

        verified_completed_records = [
            record
            for record in verified_transaction_records
            if record.get("status") == "completed"
        ]

        if (
            len(verified_transaction_records) != 2
            or verified_statuses != ["started", "completed"]
            or len(verified_completed_records) != 1
        ):

            return {
                "transaction_id": transaction_id,
                "status": "verification_failed",
                "message": (
                    "The journal repair could not be "
                    "verified. Manual review is required."
                )
            }

        completed_record = verified_completed_records[0]

        if (
            completed_record.get("operation")
                != started_record.get("operation")
            or completed_record.get("model")
                != started_record.get("model")
            or completed_record.get("changes", [])
                != started_record.get("changes", [])
        ):

            return {
                "transaction_id": transaction_id,
                "status": "verification_failed",
                "message": (
                    "The completion record does not match "
                    "the original transaction."
                )
            }

        return {
            "transaction_id": transaction_id,
            "status": "reconciled",
            "message": (
                "Missing journal completion was successfully "
                "appended and verified."
            )
        }

def _commit_memory_transaction_unlocked(
    memory,
    operation,
    model=None,
    changes=None,
    backup=True
):

    transaction_id = str(uuid.uuid4())

    try:

        # Step 1: Record that the transaction started.

        _transaction_event_unlocked(
            transaction_id=transaction_id,
            operation=operation,
            status="started",
            model=model,
            changes=changes
        )

        # Step 2: Save the updated memory.

        _save_memory_unlocked(
            memory,
            backup=backup
        )

        # Step 3: Record the successful memory change.

        _audit_event_unlocked(
            operation=operation,
            model=model,
            changes=changes,
            status="completed",
            transaction_id=transaction_id
        )

        # Step 4: Mark the transaction as completed.

        _transaction_event_unlocked(
            transaction_id=transaction_id,
            operation=operation,
            status="completed",
            model=model,
            changes=changes
        )

        return transaction_id

    except Exception as error:

        # Record that the transaction did not reach
        # its confirmed completion point.

        try:

            _transaction_event_unlocked(
                transaction_id=transaction_id,
                operation=operation,
                status="interrupted",
                model=model,
                changes=changes,
                error=repr(error)
            )

        except Exception:
            pass

        raise


def add_memory(category, fact, model=None, reason="New fact"):

    if category not in MEMORY_CATEGORIES:
        raise ValueError("Invalid memory category.")

    if not isinstance(fact, str) or not fact.strip():
        raise ValueError("Fact must be a nonempty string.")

    fact = fact.strip()

    with memory_lock():

        memory = _load_memory_unlocked()

        normalized = " ".join(fact.casefold().split())

        for existing in memory[category]:

            existing_normalized = " ".join(
                existing.casefold().split()
            )

            if normalized == existing_normalized:
                return False


        updated_memory = copy.deepcopy(memory)

        updated_memory[category].append(fact)

        # Reject invalid memory before starting a transaction.

        validate_memory(updated_memory)

        _commit_memory_transaction_unlocked(
            memory=updated_memory,
            operation="add",
            model=model,
            changes=[{
                "category": category,
                "new_fact": fact,
                "reason": reason
            }]
        )

        return True
        

def update_memory(
    category,
    old_fact,
    new_fact,
    model=None,
    reason="Updated fact"
):

    if category not in MEMORY_CATEGORIES:
        raise ValueError("Invalid memory category.")

    if not isinstance(new_fact, str) or not new_fact.strip():
        raise ValueError("New fact must be a nonempty string.")

    new_fact = new_fact.strip()

    with memory_lock():

        memory = _load_memory_unlocked()

        if old_fact not in memory[category]:
            raise ValueError("Existing fact was not found.")


        updated_memory = copy.deepcopy(memory)

        index = updated_memory[category].index(old_fact)

        updated_memory[category][index] = new_fact

        # Reject duplicates and other invalid memory
        # before starting a transaction.

        validate_memory(updated_memory)

        _commit_memory_transaction_unlocked(
            memory=updated_memory,
            operation="update",
            model=model,
            changes=[{
                "category": category,
                "old_fact": old_fact,
                "new_fact": new_fact,
                "reason": reason
            }]
        )

        return True


def retire_memory(
    category,
    fact,
    model=None,
    reason="Retired fact"
):

    if category not in MEMORY_CATEGORIES:
        raise ValueError("Invalid memory category.")

    with memory_lock():

        memory = _load_memory_unlocked()

        if fact not in memory[category]:
            raise ValueError("Existing fact was not found.")

        updated_memory = copy.deepcopy(memory)

        updated_memory[category].remove(fact)

        _commit_memory_transaction_unlocked(
            memory=updated_memory,
            operation="retire",
            model=model,
            changes=[{
                "category": category,
                "old_fact": fact,
                "reason": reason
            }]
        )

        return True



def replace_memory(
    proposed_memory,
    operation,
    model=None,
    changes=None,
    backup=True,
    expected_memory=None
):
    """
    Replace the entire shared memory in one protected transaction.

    Optionally verify that memory has not changed since it was
    originally loaded by the calling process.
    """

    if not isinstance(operation, str) or not operation.strip():
        raise ValueError(
            "A valid transaction operation is required."
        )

    operation = operation.strip()

    if model is not None and not isinstance(model, str):
        raise ValueError(
            "The model name must be a string or None."
        )

    if changes is None:
        changes = []

    if not isinstance(changes, list):
        raise ValueError(
            "Transaction changes must be provided as a list."
        )

    if not all(isinstance(change, dict) for change in changes):
        raise ValueError(
            "Every transaction change must be a dictionary."
        )

    try:
        json.dumps(
            changes,
            ensure_ascii=False,
            allow_nan=False
        )
    except (TypeError, ValueError) as error:
        raise ValueError(
            "Transaction changes must contain valid JSON data."
        ) from error

    updated_memory = copy.deepcopy(proposed_memory)

    validate_memory(updated_memory)

    if expected_memory is not None:
        expected_memory = copy.deepcopy(expected_memory)
        validate_memory(expected_memory)

    with memory_lock():

        current_memory = _load_memory_unlocked()

        # Prevent overwriting changes made by another process.

        if (
            expected_memory is not None
            and current_memory != expected_memory
        ):
            raise RuntimeError(
                "Shared memory changed since it was loaded. "
                "Replacement rejected to prevent overwriting "
                "newer changes."
            )

        if current_memory == updated_memory:
            return False

        _commit_memory_transaction_unlocked(
            updated_memory,
            operation=operation,
            model=model,
            changes=copy.deepcopy(changes),
            backup=backup
        )

        return True

# Initialize shared memory

memory = load_memory()

print("Shared memory engine initialized.")
print("User facts:", len(memory["user_facts"]))
print("Project facts:", len(memory["project_facts"]))
