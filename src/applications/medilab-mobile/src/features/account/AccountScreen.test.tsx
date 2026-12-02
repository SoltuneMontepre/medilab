import { fireEvent, screen } from "@testing-library/react-native";
import { router } from "expo-router";

import { PersonProvider } from "../../person";
import { fakeMediLab, kept } from "../../testing/fakeMediLab";
import { PERSON, person } from "../../testing/home";
import { renderApp } from "../../testing/renderApp";
import { AccountScreen } from "./AccountScreen";

jest.mock("../../config", () => ({ serverUrl: "https://lab.example" }));
jest.mock("expo-router", () => ({ router: { push: jest.fn() }, useFocusEffect: jest.fn() }));

function renderAccount() {
  return renderApp(
    <PersonProvider>
      <AccountScreen />
    </PersonProvider>,
  );
}

describe("AccountScreen", () => {
  beforeEach(() => {
    kept().clear();
    kept().set("medilab.device_key", "device-key");
    jest.mocked(router.push).mockClear();
  });

  it("shows the person's account with the server", async () => {
    const mediLab = fakeMediLab(...person());
    await renderAccount();

    expect(await screen.findByText(PERSON)).toBeOnTheScreen();
    expect(screen.getByText("https://lab.example")).toBeOnTheScreen();
    expect(screen.queryByRole("button", { name: "Lịch" })).toBeNull();
    expect(mediLab.sent.map((sent) => sent.url)).toEqual([
      "https://lab.example/medilab/api/v1/me",
      "https://lab.example/medilab/api/v1/modules",
    ]);
    await fireEvent.press(screen.getByRole("button", { name: "Cài đặt thông báo" }));
    expect(router.push).toHaveBeenCalledWith("/notification-settings");
    await fireEvent.press(screen.getByRole("button", { name: "Chữ ký của tôi" }));
    expect(router.push).toHaveBeenCalledWith("/my-signature");
  });

  it("changes the language of the app", async () => {
    fakeMediLab(...person());
    await renderAccount();

    await fireEvent.press(await screen.findByTestId("menu-language-en"));

    expect(await screen.findByRole("button", { name: "Sign out" })).toBeOnTheScreen();
    expect(kept().get("medilab.language")).toBe("en");
  });

  it("signs out on MediLab and removes the key", async () => {
    const mediLab = fakeMediLab(...person(), { status: 204 });
    await renderAccount();

    await fireEvent.press(await screen.findByRole("button", { name: "Đăng xuất" }));

    expect(await screen.findByRole("button", { name: "Đăng nhập" })).toBeOnTheScreen();
    expect(mediLab.sent[2]).toMatchObject({ method: "POST", url: "https://lab.example/medilab/api/v1/sign-out" });
    expect(kept().has("medilab.device_key")).toBe(false);
  });

  it("refuses to sign out without a connection and keeps the key", async () => {
    fakeMediLab(...person(), "unreachable");
    await renderAccount();

    await fireEvent.press(await screen.findByRole("button", { name: "Đăng xuất" }));

    expect(await screen.findByText(/Không kết nối được MediLab/)).toBeOnTheScreen();
    expect(screen.getByText(PERSON)).toBeOnTheScreen();
    expect(kept().get("medilab.device_key")).toBe("device-key");
  });
});
