"""Automatic auction closure and winner selection (PROJECT_PLAN.md §8.4).

Run every minute by a scheduler (docs/scheduling.md). Safe to run repeatedly:
items that are already closed are skipped, and each closure happens under a
row lock so a late bid and the closure can never interleave.
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from auctions.models import AuctionItem, Notification

LIVE = (AuctionItem.Status.SCHEDULED, AuctionItem.Status.ACTIVE)


def close_auction(pk):
    """Close one auction if it is due. Returns the new status, or None if nothing changed."""
    with transaction.atomic():
        item = AuctionItem.objects.select_for_update().get(pk=pk)
        if item.status not in LIVE or timezone.now() < item.end_time:
            return None

        # Highest valid bid; on equal amounts the earlier bid wins.
        top = item.bids.order_by('-amount', 'timestamp').first()
        if top:
            item.winner = top.bidder
            item.final_price = top.amount
            item.status = AuctionItem.Status.CLOSED
            notes = [
                Notification(user=top.bidder, item=item, kind=Notification.Kind.WON),
                Notification(user_id=item.seller_id, item=item, kind=Notification.Kind.SOLD),
            ]
        else:
            item.status = AuctionItem.Status.NO_WINNER
            notes = [Notification(user_id=item.seller_id, item=item, kind=Notification.Kind.NO_WINNER)]

        item.save(update_fields=['winner', 'final_price', 'status'])
        Notification.objects.bulk_create(notes)
        return item.status


class Command(BaseCommand):
    help = 'Start scheduled auctions whose start time has passed and close auctions whose end time has passed.'

    def handle(self, *args, **options):
        now = timezone.now()
        started = AuctionItem.objects.filter(
            status=AuctionItem.Status.SCHEDULED, start_time__lte=now, end_time__gt=now
        ).update(status=AuctionItem.Status.ACTIVE)

        due = AuctionItem.objects.filter(status__in=LIVE, end_time__lte=now).values_list('pk', flat=True)
        results = [close_auction(pk) for pk in list(due)]
        with_winner = results.count(AuctionItem.Status.CLOSED)
        without_winner = results.count(AuctionItem.Status.NO_WINNER)

        self.stdout.write(self.style.SUCCESS(
            f'{timezone.localtime(now):%Y-%m-%d %H:%M:%S} started {started}, '
            f'closed {with_winner} with a winner, {without_winner} with no winner.'
        ))
