from django.conf import settings
from django.core.management.base import BaseCommand

from complaints.similarity import similarity


def evaluate(pairs, threshold):
    """(precision, recall, mistakes) for labelled pairs at one threshold."""
    tp = fp = fn = 0
    mistakes = []
    for a, b, same in pairs:
        score = similarity(a, b)
        guess = score >= threshold
        tp += guess and same
        fp += guess and not same
        fn += same and not guess
        if guess != same:
            mistakes.append((score, same, a, b))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return precision, recall, mistakes


class Command(BaseCommand):
    help = "Score the duplicate matcher on the labelled pairs in tests/duplicate_pairs.py."

    def handle(self, *args, **options):
        from tests.duplicate_pairs import HOLDOUT, TUNE

        for name, pairs in (("tune", TUNE), ("holdout", HOLDOUT)):
            self.stdout.write(f"\n{name}: {len(pairs)} pairs")
            for threshold in (0.4, 0.5, 0.6, 0.7, 0.8):
                precision, recall, _ = evaluate(pairs, threshold)
                mark = "  <- current" if threshold == settings.DUPLICATE_THRESHOLD else ""
                self.stdout.write(
                    f"  threshold {threshold}: precision {precision:.2f}, recall {recall:.2f}{mark}"
                )
            for score, same, a, b in evaluate(pairs, settings.DUPLICATE_THRESHOLD)[2]:
                kind = "missed" if same else "false alarm"
                self.stdout.write(f"  {kind} {score}: {a!r} / {b!r}")
