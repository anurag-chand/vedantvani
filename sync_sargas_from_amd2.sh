#!/bin/bash
REMOTE="ubuntu@amd2:/home/ubuntu/valmiki_ramayana/sargas/"
LOCAL="/home/anurag/Projects/vedantvani/public/data/valmiki-ramayana/sargas/"

echo "Starting automated continuous sync from amd2..."
while true; do
    rsync -avz --update "$REMOTE" "$LOCAL" > /dev/null 2>&1
    sleep 30
done
