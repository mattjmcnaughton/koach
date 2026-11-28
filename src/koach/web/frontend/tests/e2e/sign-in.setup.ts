import { test as setup } from "@playwright/test";
import { signedInState } from "../../playwright.config";
import { signInAs } from "./keycloak";

setup("sign in as Ada", async ({ page }) => {
  await signInAs(page, "ada");
  await page.context().storageState({ path: signedInState });
});
