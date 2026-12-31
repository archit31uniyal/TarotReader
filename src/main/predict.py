from anthropic import Anthropic
import os
import pandas as pd
import random

def create_marseille_context():
    tarot_card_info = pd.read_csv("tarot_cards/tarot_card_summaries.csv").reset_index(drop=True)
    return tarot_card_info

def pick_random_card(numbers_picked: list[int]) -> int:
    choices = list(set(range(0, 79)) - numbers_picked)
    # Pick a single random integer
    card_number = random.choice(choices)
    numbers_picked.append(card_number)
    if len(numbers_picked) >= 3:
        numbers_picked.clear()
    return card_number
