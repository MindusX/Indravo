// Formulaire carte hébergé par Tranzak : le numéro de carte ne passe jamais par Indravo.
(() => {
  const box = document.getElementById("tranzak-card");
  const button = document.getElementById("card-pay");
  const fail = (message) => { document.getElementById("pay-error").textContent = message || box.dataset.error; };
  const script = document.createElement("script");
  script.src = "https://tranzak.co/js/tranzak-card.js";
  script.onerror = () => fail();
  script.onload = async () => {
    try {
      await window.TranzakCard.mount({ containerId: "tranzak-card", clientSecret: box.dataset.secret, publishableKey: box.dataset.key });
      button.disabled = false;
    } catch (error) { fail(error.message); }
  };
  document.head.append(script);
  button.onclick = async () => {
    button.disabled = true;
    fail(" ");
    try {
      await window.TranzakCard.confirm({
        onSuccess: () => location.assign(box.dataset.done),
        onError: (error) => { button.disabled = false; fail(error?.message); },
      });
    } catch (error) { button.disabled = false; fail(error.message); }
  };
})();
