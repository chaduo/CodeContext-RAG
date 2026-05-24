from tokenizer import count_tokens
TRUNCATED_MARKER = "[... truncated {removed} chars ...]"
SNIP_PLACEHOLDER = "[Content snipped - re-read if needed]"
def truncate_text_keep_edges(text:str,max_chars:int)->str:
    # NOTE:
    # Layer 1 / budget truncation 的轻量压缩策略。
    # 当单条 tool result 太长时，只压缩这条消息，不影响 system/user/assistant。
    # 保留头尾是因为开头常有结构信息，结尾常有报错或最新结果。

    if len(text) <= max_chars:
        return text
    marker = TRUNCATED_MARKER.format(removed=len(text)-max_chars) 
    keep_each = (max_chars - len(marker) - 4) // 2
    return (
        text[:keep_each]
        + "\n\n"
        + marker
        + "\n\n"
        + text[-keep_each:]
    )
# NOTE: 记录自己的理解
# TODO: 后面要补的功能
# FIXME: 当前已知问题
def compress_tool_message(message: dict,max_chars: int) -> dict:
    # NOTE:只压缩tool消息，因为工具的过程一般最长，为什么工具过程长？
    # 因为工具的内容一般是读取文件、调用外部API等，这些操作可能会返回大量数据，而这些数据可能并不总是需要完整保留在上下文中。通过压缩工具消息，可以减少上下文的长度，从而节省token使用量，提高模型的响应效率。
    # TODO: 后面要补的功能
    # FIXME: 当前已知问题
    if message.get("role") != "tool":
        return message
    content = message.get("content", "")
    if not isinstance(content, str):
        return message
    compressed = dict(message)
    compressed["content"] = truncate_text_keep_edges(content, max_chars)
    return compressed
def budget_truncate_messages(messages: list[dict], max_chars_per_tool: int) -> list[dict]:
    compressed_messages = []
    for message in messages:
        compressed = compress_tool_message(message, max_chars=max_chars_per_tool)
        compressed_messages.append(compressed)
    return compressed_messages
def count_message_tokens(message: dict) -> int:
    content = message.get("content", "")

    if isinstance(content, str):
        return count_tokens(content)

    return count_tokens(str(content))


def count_messages_tokens(messages: list[dict]) -> int:
    total = 0

    for message in messages:
        total += count_message_tokens(message)

    return total
def snip_tool_message(message: dict) -> dict:
    """Replace a tool message content with a placeholder."""
    if message.get("role") != "tool":
        return message

    content = message.get("content", "")
    if not isinstance(content, str):
        return message

    snipped = dict(message)
    snipped["content"] = SNIP_PLACEHOLDER
    return snipped
def stale_snip_messages(messages: list[dict], keep_recent_results: int) -> list[dict]:
    """Snip stale tool messages.

    Rules:
    1. For repeated read_file on the same file_path, keep only the latest one.
    2. Keep only the most recent N tool messages.
    """
    tool_indices = []

    for i, message in enumerate(messages):
        if message.get("role") == "tool":
            tool_indices.append(i)

    if not tool_indices:
        return messages

    indices_to_keep = set(tool_indices[-keep_recent_results:])
    stale_read_file_indices = find_stale_read_file_indices(messages)

    snipped_messages = []

    for i, message in enumerate(messages):
        should_snip = False

        if i in stale_read_file_indices:
            should_snip = True

        if i in tool_indices and i not in indices_to_keep:
            should_snip = True

        if should_snip:
            snipped_messages.append(snip_tool_message(message))
        else:
            snipped_messages.append(message)

    return snipped_messages
def compress_messages(
    messages: list[dict],
    max_chars_per_tool: int,
    keep_recent_results: int,
) -> tuple[list[dict], dict]:
    """Run the two-layer context compression pipeline."""
    before_tokens = count_messages_tokens(messages)

    after_budget = budget_truncate_messages(
        messages,
        max_chars_per_tool=max_chars_per_tool,
    )

    after_budget_tokens = count_messages_tokens(after_budget)

    after_snip = stale_snip_messages(
        after_budget,
        keep_recent_results=keep_recent_results,
    )

    after_snip_tokens = count_messages_tokens(after_snip)

    stats = {
        "before_tokens": before_tokens,
        "after_budget_tokens": after_budget_tokens,
        "after_snip_tokens": after_snip_tokens,
        "budget_saved_tokens": before_tokens - after_budget_tokens,
        "snip_saved_tokens": after_budget_tokens - after_snip_tokens,
        "total_saved_tokens": before_tokens - after_snip_tokens,
        "total_save_ratio": (
            round((before_tokens - after_snip_tokens) / before_tokens * 100, 2)
            if before_tokens > 0
            else 0
        ),
    }

    return after_snip, stats
def find_stale_read_file_indices(messages: list[dict]) -> set[int]:
    """Find old read_file tool results for the same file_path."""
    latest_index_by_file = {}

    for i, message in enumerate(messages):
        if message.get("role") != "tool":
            continue
        if message.get("tool_name") != "read_file":
            continue

        file_path = message.get("file_path")
        if not file_path:
            continue

        latest_index_by_file[file_path] = i

    stale_indices = set()

    for i, message in enumerate(messages):
        if message.get("role") != "tool":
            continue
        if message.get("tool_name") != "read_file":
            continue

        file_path = message.get("file_path")
        if not file_path:
            continue

        if latest_index_by_file.get(file_path) != i:
            stale_indices.add(i)

    return stale_indices
if __name__ == "__main__":
    messages = [
        {"role": "user", "content": "开始"},
        {
            "role": "tool",
            "tool_name": "read_file",
            "file_path": "agent.py",
            "content": "old agent content " * 50,
        },
        {
            "role": "tool",
            "tool_name": "read_file",
            "file_path": "memory.py",
            "content": "memory content " * 50,
        },
        {"role": "assistant", "content": "继续"},
        {
            "role": "tool",
            "tool_name": "read_file",
            "file_path": "agent.py",
            "content": "new agent content " * 50,
        },
    ]

    snipped = stale_snip_messages(
        messages,
        keep_recent_results=3,
    )

    for i, message in enumerate(snipped):
        print("=" * 20, i, message.get("role"), message.get("tool_name", ""), message.get("file_path", ""), "=" * 20)
        print(message.get("content", "[NO CONTENT]")[:120])