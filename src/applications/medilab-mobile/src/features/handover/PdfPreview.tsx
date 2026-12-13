import { StyleSheet, View } from "react-native";
import { WebView, type WebViewMessageEvent } from "react-native-webview";

import { useSession } from "../../session";
import { colors, radius } from "../../theme";

// MediLab's own PDF viewer, which it serves to anyone; the record's PDF is opened in it from the phone.
const VIEWER = "/web/static/lib/pdfjs/web/viewer.html?file=";
// Pixels from the bottom of the PDF that count as its end.
const END_MARGIN = 8;

/** The script that opens the PDF in the viewer and says "end" once the reader reached its last page's bottom, or when
 * the whole PDF fits without scrolling. */
export function viewerScript(pdf: string): string {
  return `(function () {
  var data = ${JSON.stringify(pdf)};
  function bytes(text) {
    var raw = atob(text);
    var out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  function start() {
    var app = window.PDFViewerApplication;
    if (!app || !app.initializedPromise) return setTimeout(start, 100);
    app.initializedPromise.then(function () {
      var container = document.getElementById("viewerContainer");
      function check() {
        if (app.pagesCount && container.scrollTop + container.clientHeight >= container.scrollHeight - ${END_MARGIN}) {
          window.ReactNativeWebView.postMessage("end");
        }
      }
      container.addEventListener("scroll", check, { passive: true });
      app.eventBus.on("pagesloaded", function () { setTimeout(check, 100); });
      app.open({ data: bytes(data) });
    });
  }
  start();
})();
true;`;
}

/** The handover record as the PDF that will be issued, read on the phone; `onEnd` is called once the customer
 * reached its end. */
export function PdfPreview({ pdf, onEnd, label }: Readonly<{ pdf: string; onEnd: () => void; label: string }>) {
  const { serverUrl } = useSession();

  function message(event: WebViewMessageEvent) {
    if (event.nativeEvent.data === "end") {
      onEnd();
    }
  }

  return (
    <View style={styles.frame} accessibilityLabel={label} testID="handover-pdf">
      <WebView
        source={{ uri: serverUrl + VIEWER }}
        injectedJavaScript={viewerScript(pdf)}
        onMessage={message}
        originWhitelist={[serverUrl]}
        setSupportMultipleWindows={false}
        nestedScrollEnabled
      />
    </View>
  );
}

const styles = StyleSheet.create({
  frame: {
    height: 480,
    borderRadius: radius.surface,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: "hidden",
  },
});
