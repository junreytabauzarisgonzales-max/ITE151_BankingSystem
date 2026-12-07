import { DiditSdk } from "@didit-protocol/sdk-web";

const openSdk = document.querySelector("#open-sdk");
const hostedLink = document.querySelector("#hosted-link");
const status = document.querySelector("#status");

if (hostedLink.href) {
  openSdk.hidden = false;
  openSdk.addEventListener("click", () => {
    DiditSdk.shared.onComplete = () => {
      status.textContent = "Return to BuhnRop Bank and select Check verification status.";
    };
    DiditSdk.shared.startVerification({ url: hostedLink.href });
  });
}
