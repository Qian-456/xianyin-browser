"""Qwen replay with one bounded argument repair and redacted call telemetry."""
import json
import time

from channel import Channel as Replay


FIELDS = {"search": "search", "open_link": "link", "fill_form": "values", "finish": "answer"}


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def _decode(item, record):
    name = item.get("name")
    raw = item.get("arguments")
    field = FIELDS.get(name) if isinstance(name, str) else None
    record.update(tool=name if field else "unknown", arg_type=type(raw).__name__,
                  arg_length=len(raw) if isinstance(raw, str) else None)
    if not field:
        return None, "unknown_tool"
    if not isinstance(raw, str):
        return None, "arguments_not_string"
    try:
        args = json.loads(raw, object_pairs_hook=_object)
        if not isinstance(args, dict):
            return None, "not_object"
        record["required_present"] = field in args
        if field not in args:
            return None, "missing_field"
        if len(args) != 1:
            return None, "extra_field"
        value = args[field]
        if not isinstance(value, str) or not value.strip():
            return None, "expected_nonempty_string"
        if name == "open_link" and not (
                value.isascii() and value.isdigit() and len(value) <= 9):
            return None, "invalid_link_index"
        if name == "fill_form":
            record["nested"] = True
            fields = json.loads(value, object_pairs_hook=_object)
            if not isinstance(fields, dict) or not fields or not all(
                    k.isascii() and k.isdigit() and len(k) <= 9 and str(int(k)) == k
                    and isinstance(v, str) for k, v in fields.items()):
                return None, "invalid_field_map"
            return {"fill": fields}, None
        return args, None
    except json.JSONDecodeError as exc:
        record["error_offset"] = exc.pos
        return None, "invalid_json"
    except (ValueError, RecursionError):
        return None, "invalid_or_duplicate_key"


class CheckedReplay(Replay):
    def turn(self, text, stats, final):
        if getattr(self, "pending", None):
            self._result(self.pending, text)
            self.pending = None
        else:
            self.send("conversation.item.create", item=dict(
                type="message", role="user", content=[dict(type="input_text", text=text)]))
        if final:
            self.send("session.update", session=dict(tools=[], instructions=(
                "Now return your final answer as plain text from the evidence. No more actions. "
                "For short factual questions give only the requested value. State uncertainty if missing.")))
            self.until("session.updated")
        for attempt in range(2):
            start = time.monotonic()
            self.send("response.create")
            response = self.until("response.done")["response"]
            record = dict(ms=round(1000 * (time.monotonic() - start)),
                          usage=response.get("usage"), status=response.get("status"),
                          repair=bool(attempt))
            stats.append(record)
            if record["status"] != "completed":
                record["error"] = "response_not_completed"
                return {"tool_error": record["error"]}
            output = response.get("output") or []
            calls = [item for item in output if item.get("type") == "function_call"]
            record["tool_count"] = len(calls)
            if not calls:
                answer = "".join(part.get("text", "") for item in output
                                 for part in item.get("content", []))
                if not answer.strip():
                    record["error"] = "empty_response"
                    return {"tool_error": record["error"]}
                return {"answer": answer}
            if final and len(calls)==1 and calls[0].get("name")=="finish":
                action,error=_decode(calls[0],record)
                if not error:return action
            if final or len(calls) != 1 or not isinstance(calls[0].get("call_id"), str) or not calls[0]["call_id"].strip():
                record["error"] = ("unexpected_final_call" if final else
                                   "multiple_calls" if len(calls) != 1 else "missing_call_id")
                return {"tool_error": record["error"]}
            call = calls[0]
            action, error = _decode(call, record)
            if error is None:
                self.pending = call["call_id"]
                return action
            record["error"] = error
            if attempt:
                return {"tool_error": error}
            field = FIELDS.get(record["tool"])
            hint = (f"Use exactly one nonempty string field named {field}."
                    if field else "Select a declared tool.")
            if field == "values":
                hint += " Encode the index-to-string map as a JSON string."
            self._result(call["call_id"], f"Not executed: {error}. {hint} Retry once.")

    def _result(self, call_id, text):
        self.send("conversation.item.create", item=dict(
            type="function_call_output", call_id=call_id, output=text))
