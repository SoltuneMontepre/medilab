import type { ComponentProps } from "react";
import { View } from "react-native";

// The web view, which draws nothing; a test reaches the end of its page by firing message on it with "end".
export function WebView(props: ComponentProps<typeof View> & { source?: unknown; injectedJavaScript?: string }) {
  return <View testID="webview" {...props} />;
}
