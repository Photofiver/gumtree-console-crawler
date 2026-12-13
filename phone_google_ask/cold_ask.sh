set -euo pipefail
# Retry only a transient DNS failure, never a refusal or a verification page.
for attempt in 1 2; do
  rm -f google-ai-ask-result.json
  adb shell rm -f /sdcard/Android/data/com.photofiver.phonebrowser/files/google-ai-ask-result.json
  timeout -k 5s 125s adb shell am instrument -w -r -e q_b64 "$QUESTION_B64" -e class com.photofiver.phonebrowser.GoogleAskTest com.photofiver.phonebrowser.test/androidx.test.runner.AndroidJUnitRunner | tee google-ai-ask-instrumentation.txt
  grep -q 'OK (1 test)' google-ai-ask-instrumentation.txt
  adb pull /sdcard/Android/data/com.photofiver.phonebrowser/files/google-ai-ask-result.json google-ai-ask-result.json
  if [[ "$attempt" == 2 ]] || ! jq -e '(.aiResponseReady != true) and ((.page.text // "") | contains("net::ERR_NAME_NOT_RESOLVED"))' google-ai-ask-result.json >/dev/null; then
    break
  fi
  sleep 2
done
cat google-ai-ask-result.json
