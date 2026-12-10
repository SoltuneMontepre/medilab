import { act, fireEvent, screen } from "@testing-library/react-native";
import { DeviceEventEmitter, Platform, Text, TextInput } from "react-native";

import { renderSignedIn } from "../../testing/renderSignedIn";
import { Screen } from "./Screen";

jest.mock("expo-router", () => ({ router: { back: jest.fn(), push: jest.fn() } }));

describe("Screen", () => {
  it("keeps its footer above the keyboard on Android, whose window does not shrink for it", async () => {
    jest.replaceProperty(Platform, "OS", "android");
    await renderSignedIn(
      <Screen title="Trợ lý" scroll={false} footer={<TextInput testID="footer" />}>
        <Text>Nội dung</Text>
      </Screen>,
    );
    const avoiding = (await screen.findByTestId("footer")).parent;
    if (!avoiding) {
      throw new Error("The footer has no parent.");
    }

    // The screen is 752 points high below its navbar, and the keyboard's top is at 452.
    await fireEvent(avoiding, "layout", {
      persist: () => undefined,
      nativeEvent: { layout: { x: 0, y: 52, width: 400, height: 700 } },
    });
    await act(async () => {
      DeviceEventEmitter.emit("keyboardDidShow", {
        endCoordinates: { screenX: 0, screenY: 452, width: 400, height: 300 },
      });
    });

    expect(avoiding).toHaveStyle({ paddingBottom: 300 });
  });
});
