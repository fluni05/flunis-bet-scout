#!/bin/bash
# Can a GitHub (US) server read Ladbrokes AU / Neds prices? (Same Entain prices as Betcha/TAB NZ.)
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
for u in \
  "https://api.ladbrokes.com.au/v2/sport/event-request?category_ids=%5B%2271955b54-62f6-4ac5-abaa-df88cad0aeef%22%5D" \
  "https://api.neds.com.au/v2/sport/event-request?category_ids=%5B%2271955b54-62f6-4ac5-abaa-df88cad0aeef%22%5D" \
  "https://api.ladbrokes.com.au/v2/sport/categories" \
  "https://www.ladbrokes.com.au/sports/soccer" \
  "https://api.betcha.co.nz/v2/sport/categories" \
  "https://api.tab.co.nz/v2/sport/categories" ; do
  echo "=== $u"
  curl -s -m 25 -A "$UA" -H "Accept: application/json" -o /tmp/o -w "HTTP %{http_code} %{size_download}B\n" "$u"
  head -c 400 /tmp/o; echo
done
