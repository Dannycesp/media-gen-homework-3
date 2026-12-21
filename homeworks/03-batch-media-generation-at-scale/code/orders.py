"""Homework 3: turn the course's 200 orders into worker rows for one storybook page per child."""

from batch_jobs import Order

SCENES = (
    "a sunny meadow with wild flowers",
    "a cozy bedroom with a big window",
    "a treehouse in a green forest",
    "a garden with a wooden bench on a spring morning",
    "a bright playroom with a round rug",
)


def gift(order: Order) -> str:
    """One page shows one gift: the first on the child's wishlist."""
    return order["wishlist"].split(",")[0].strip()


def fill_order(index: int, order: Order) -> Order:
    """Keep the row and add the text fields the Module 1 worker needs."""
    wanted, scene = gift(order), SCENES[index % len(SCENES)]
    return {
        **order,
        "wish": f"{order['name']} wished for this gift: {wanted}.",
        "greeting": f"Hello {order['name']}! Turn the page: today's story is about your gift, {wanted}.",
        "prompt": (
            f"A whimsical children's storybook illustration of a happy {order['age']}-year-old child "
            f"using their gift: {wanted}. The child and the gift are large and clear in the center. "
            f"The scene is {scene}. Warm, vibrant colors, soft light. "
            "No text, no letters, no logos, no brand names."
        ),
    }


def picture_brief(order: Order) -> str:
    """The homework's checklist for the judge, with the gift the page shows."""
    return (
        f"Storybook scene: {order['prompt']}\n"
        f"Must show: a child using this gift: {gift(order)}.\n"
        "Must not show: lettering or logos."
    )
