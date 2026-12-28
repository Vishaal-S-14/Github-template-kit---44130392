# Prompt 01: Classify app reviews

**Task:** classify each app review as Bug, Feature Request, Praise or Other

## Weak prompt (before)
```
Tell me which of these app reviews are bugs or feature requests.
```

## Improved prompt (after)
```
ROLE: You are a product analyst who triages app store reviews for a product manager.
TASK: Classify each review as exactly one of Bug, Feature Request, Praise or Other.
CONTEXT: The reviews come from a mobile app on Android and iOS. They can be very short, can ask for two features at once, and can be written in a language other than English. Usernames have already been removed.
INSTRUCTIONS / CONSTRAINTS: Use only these four labels. Something broken or not working is Bug. A request for something new is Feature Request, even if it asks for two features. Positive feedback with no request is Praise. Anything else is Other. If a review contains both a bug and a request, choose the main complaint. Classify non-English reviews by their meaning. Do not invent review_ids, do not count anything, and do not explain your choices.
FORMAT / AUDIENCE / TONE: Return JSON only, in the form {"results": [{"review_id": "...", "label": "..."}]}, one entry per review, in the same order, with no extra text. The audience is a product manager, so keep the labels neutral and consistent.
```

## Scores (1 to 5)
| Tool | Version | Relevance | Format | Tone | Accuracy |
|------|---------|-----------|--------|------|----------|
| ChatGPT | before | 4 | 2 | 2 | 3 |
| ChatGPT | after | 4 | 5 | 5 | 4 |
| Gemini | before | 3 | 2 | 3 | 4 |
| Gemini | after | 4 | 5 | 4 | 5 |
| Claude | before | 4 | 2 | 4 | 4 |
| Claude | after | 5 | 5 | 4 | 4 |
| Copilot | before | 4 | 2 | 2 | 1 |
| Copilot | after | 5 | 4 | 5 | 5 |

## Failure observed
With the weak prompt the tools answered in free text with no fixed labels, so the output could not be read by code, and reviews that fit neither category or asked for two things were handled inconsistently.

![Weak prompt result](weak-prompt-result.png)

## Change made
Rewrote the one-line prompt into the structured ROLE / TASK / CONTEXT / INSTRUCTIONS / FORMAT prompt. It fixes the four allowed labels, adds rules for reviews that ask for two features and for non-English reviews, and requires JSON-only output.

## Result after change
Improved

![Strong prompt result](strong-prompt-result.png)

## Honest conclusion
The structured prompt improved format and consistency across the tools. Label accuracy was already good with the weak prompt, so most of the gain came from the fixed labels and JSON output. Tested on only 10 reviews.
