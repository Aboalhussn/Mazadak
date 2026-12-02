# Scheduling automatic auction closure

`close_auctions` starts scheduled auctions whose opening time has passed. It also closes auctions whose closing time has passed: it records the winner and final price (or `no_winner`) and notifies the winner and the seller.

It must run **every minute**. It is safe to run as often as you like, because auctions that are already closed are skipped.

```bash
venv\Scripts\python.exe manage.py close_auctions
```

Sample output:

```
2026-10-31 14:05:00 started 0, closed 1 with a winner, 0 with no winner.
```

> Bidding never depends on this command. Every bid checks the opening and closing times itself, so a bid after the closing time is refused even if the command has not run yet. Until the command runs, the item page shows "Bidding has closed. The result will appear here in a moment."

## Windows (development and the local demo): Task Scheduler

Create the task once, from a Command Prompt:

```bat
schtasks /Create /TN "Mazad close_auctions" /SC MINUTE /MO 1 /F ^
  /TR "\"C:\Users\asus\online_auction\venv\Scripts\python.exe\" \"C:\Users\asus\online_auction\manage.py\" close_auctions"
```

- The task runs every minute while you are logged in to Windows.
- Run it immediately: `schtasks /Run /TN "Mazad close_auctions"`
- Check its last run: `schtasks /Query /TN "Mazad close_auctions" /V /FO LIST`
- Remove it: `schtasks /Delete /TN "Mazad close_auctions" /F`

If you move the project, update the two paths in `/TR`.

## Linux server (deployment): cron

Run `crontab -e` and add:

```cron
* * * * * cd /srv/online_auction && venv/bin/python manage.py close_auctions >> logs/close_auctions.log 2>&1
```

## Why not only close auctions when someone opens the page?

The plan (§8.4) requires that closure does **not** depend on a visitor. With the scheduler, the winner and seller are notified within about a minute of the closing time, even if nobody opens the auction page.
