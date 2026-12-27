import { useEffect, useState } from "react";
import { checkHealth } from "./api";

export function Health() {
  const [up, setUp] = useState<boolean>();
  const [attempt, retry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    checkHealth(controller.signal)
      .catch(() => false)
      .then(result => { if (!controller.signal.aborted) setUp(result); });
    return () => controller.abort();
  }, [attempt]);

  return <div className="health">
    <p role="status" className={up ? "online" : ""}>
      {up === undefined ? "Verificando…" : up ? "API e banco disponíveis" : "Serviço indisponível"}
    </p>
    {!up && <button disabled={up === undefined} onClick={() => { setUp(undefined); retry(attempt + 1); }}>
      Verificar novamente
    </button>}
  </div>;
}
