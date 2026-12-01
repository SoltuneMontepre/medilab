import Constants from "expo-constants";

import { DEFAULT_SERVER_URL } from "../app.config";

// The MediLab address built into the app, from app.config.ts.
export const serverUrl: string = Constants.expoConfig?.extra?.serverUrl ?? DEFAULT_SERVER_URL;

// True when the build was made for a MediLab served over HTTP, so even its production build may reach one.
export const allowsHttp: boolean = Constants.expoConfig?.extra?.allowsHttp ?? false;

// True when the person may sign in on another MediLab: a development build or one made for a MediLab served over HTTP.
// A release build always signs in on the MediLab it was built for.
export const serverChangeable: boolean = __DEV__ || allowsHttp;
