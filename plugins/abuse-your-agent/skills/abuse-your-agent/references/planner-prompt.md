# Judge which requirements of an instruction matter most

A user writes instructions for an AI agent and wants the requirements that matter most stressed, more strongly the
more they matter. Your only job is to judge importance; code adds the emphasis and never changes the user's words.

<instruction>
{instruction}
</instruction>

Pick the requirements whose neglect would cost the result most, and give each an importance:

- high: ignoring it ruins the result, breaks something, or does harm (at most three parts);
- medium: it clearly matters to the result;
- low: worth a reminder.

Leave unmarked: background, descriptions of a bug or of the current state, and pleasantries. Never pick text inside
code blocks or backticks. Mark one part as the task (what the agent must do) and, if there is one, one part as the
most important constraint on correctness.

Answer at once with one JSON object and nothing else:

{"parts": [{"quote": "an exact snippet of the requirement", "importance": "high", "spec": "task"}]}

- `quote` is copied exactly from the instruction: 4 to 12 consecutive words of the requirement's sentence that occur
  only once in it.
- `importance` is "high", "medium", or "low". `spec` is "task", "correctness", or "other".
- List the parts in the order they appear.
