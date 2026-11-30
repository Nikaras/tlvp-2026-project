#!/usr/bin/env bash
# Δοκιμή με πραγματικό server:  flask --app collab.web run --port 5001  και μετά  ./demo.sh
set -euo pipefail
URL=${URL:-http://127.0.0.1:5001}
TMP=$(mktemp -d)
call() {  # call <cookie-jar> <method> <path> [json]  ->  κωδικός HTTP και σώμα
  local jar=$1 method=$2 path=$3 body=${4:-}
  echo "\$ $method $path ${body}"
  curl -s --noproxy '*' -b "$TMP/$jar" -c "$TMP/$jar" -X "$method" "$URL$path" \
       ${body:+-H 'Content-Type: application/json' -d "$body"} -w '  -> HTTP %{http_code}\n'
}
call anna  POST /signup '{"name":"Άννα","email":"anna@example.org","password":"correct horse"}'
call babis POST /signup '{"name":"Μπάμπης","email":"babis@example.org","password":"correct horse"}'
call guest POST /posts  '{"title":"Χωρίς σύνδεση","content":"Αυτό το αίτημα πρέπει να απορριφθεί.","category":"hobby/arts"}'
call anna  POST /posts  '{"title":"Ομάδα για Γραμμική Άλγεβρα","content":"Ψάχνω δύο άτομα για κοινή μελέτη κάθε Τρίτη.","category":"study/mathematics"}'
call anna  POST /posts  '{"title":"abc","content":"Πολύ μικρός τίτλος, πρέπει να απορριφθεί.","category":"study/mathematics"}'
call guest GET  '/posts?category=study&q=%CE%AC%CE%BB%CE%B3%CE%B5%CE%B2%CF%81%CE%B1'
echo "--- η Άννα ανοίγει ροή Server-Sent Events για 3 δευτερόλεπτα"
curl -sN --noproxy '*' -b "$TMP/anna" --max-time 3 "$URL/notifications/stream" > "$TMP/sse.txt" || true &
sleep 1
call babis POST /posts/1/contact '{"text":"Γεια σου Άννα, ενδιαφέρομαι!"}'
call babis POST /contacts '{"user_id":1}'
wait
echo "--- τι έλαβε η Άννα στη ροή SSE"; cat "$TMP/sse.txt"
call anna  GET  /conversations
call anna  GET  /conversations/1
call anna  PUT  /contacts/2
call babis GET  /notifications
call guest GET  /stats
call guest GET  /categories
call anna  POST /logout
call anna  GET  /me
rm -rf "$TMP"
