from time import perf_counter

from groq import AsyncGroq

from .config import settings

from .schemas import (
    GenerationRequest,
    GenerationResponse,
    LLMAnswer
)

from .prompts import (
    SYSTEM_PROMPT,
    ABSTENTION_MESSAGE,
    build_user_prompt
)


def abstain(start, simulated=False):

    return GenerationResponse(
        answer=ABSTENTION_MESSAGE,
        cited_chunk_ids=[],
        abstained=True,
        input_tokens=0,
        output_tokens=0,
        latency_ms=(
            perf_counter() - start
        ) * 1000,
        simulated=simulated
    )


async def generate_answer(
    request: GenerationRequest,
    client: AsyncGroq | None
):

    start = perf_counter()

    simulated = settings.llm_mode == "mock"

    if not request.contexts:

        return abstain(
            start,
            simulated=simulated
        )

    if simulated:

        first_chunk = request.contexts[0]

        return GenerationResponse(
            answer=(
                "[SIMULATED RESPONSE] "
                + first_chunk.text[:500]
            ),
            cited_chunk_ids=[
                first_chunk.chunk_id
            ],
            abstained=False,
            input_tokens=0,
            output_tokens=0,
            latency_ms=(
                perf_counter() - start
            ) * 1000,
            simulated=True
        )

    if client is None:
        raise RuntimeError(
            "Groq client unavailable"
        )

    response = await client.chat.completions.create(

        model=settings.groq_model,

        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": build_user_prompt(
                    request.question,
                    request.contexts
                )
            }
        ],

        response_format={
            "type": "json_object"
        },

        max_completion_tokens=(
            settings.llm_max_output_tokens
        )
    )

    content = (
        response.choices[0].message.content
    )

    if not content:

        raise ValueError(
            "Empty response from Groq"
        )

    parsed = LLMAnswer.model_validate_json(
        content
    )

    valid_ids = {
        chunk.chunk_id
        for chunk in request.contexts
    }

    citations = list(
        dict.fromkeys(
            parsed.cited_chunk_ids
        )
    )

    invalid_citations = any(
        chunk_id not in valid_ids
        for chunk_id in citations
    )

    must_abstain = (
        parsed.abstained
        or invalid_citations
        or not citations
        or not parsed.answer.strip()
    )

    usage = response.usage

    return GenerationResponse(

        answer=(
            ABSTENTION_MESSAGE
            if must_abstain
            else parsed.answer
        ),

        cited_chunk_ids=(
            [] if must_abstain
            else citations
        ),

        abstained=must_abstain,

        input_tokens=(
            usage.prompt_tokens
            if usage else 0
        ),

        output_tokens=(
            usage.completion_tokens
            if usage else 0
        ),

        latency_ms=(
            perf_counter() - start
        ) * 1000,

        simulated=False
    )