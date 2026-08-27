TOKENS_PER_MILLION = 1_000_000


MODEL_PRICING = {
    "qwen3-max": [
        {
            "max_input_tokens": 32_000,
            "input_rmb_per_million": 2.5,
            "output_rmb_per_million": 10.0,
        },
        {
            "max_input_tokens": 128_000,
            "input_rmb_per_million": 4.0,
            "output_rmb_per_million": 16.0,
        },
        {
            "max_input_tokens": 256_000,
            "input_rmb_per_million": 7.0,
            "output_rmb_per_million": 28.0,
        },
    ],
}


def calculate_estimated_cost(model, input_tokens, output_tokens):
    tiers = MODEL_PRICING.get(model.lower())

    if not tiers:
        return {
            "input_cost_rmb": 0.0,
            "output_cost_rmb": 0.0,
            "estimated_cost_rmb": 0.0,
        }

    selected_tier = tiers[-1]
    for tier in tiers:
        if input_tokens <= tier["max_input_tokens"]:
            selected_tier = tier
            break

    input_cost = (
        input_tokens
        / TOKENS_PER_MILLION
        * selected_tier["input_rmb_per_million"]
    )
    output_cost = (
        output_tokens
        / TOKENS_PER_MILLION
        * selected_tier["output_rmb_per_million"]
    )

    return {
        "input_cost_rmb": input_cost,
        "output_cost_rmb": output_cost,
        "estimated_cost_rmb": input_cost + output_cost,
    }
