import { useEffect, useMemo, useState } from "react";
import { getActiveRouter, getAvailableRouters } from "../../services/routersApi.js";
import { authorizeDeployment, generateConfiguration, getConfigurationDomains } from "../../services/configurationApi.js";
import { getAiProviders } from "../../services/aiApi.js";
import { DeploymentAuthorizationModal } from "../../components/modals/DeploymentAuthorizationModal.jsx";
import { displayValue } from "../../utils/formatters.js";
import { getRequest, listRequests, requestAction } from "../../services/requestsApi.js";
import { ApprovalRequestModal, requestLabel, statusLabel } from "../RequestViews.jsx";

export function ChatWorkspacePage({ deploymentRequestId, onDeploymentRequestOpened }) {
  const [routers, setRouters] = useState([]);
  const [selectedRouterId, setSelectedRouterId] = useState("");
  const [domains, setDomains] = useState([]);
  const [selectedDomain, setSelectedDomain] = useState("");
  const [requestText, setRequestText] = useState("");
  const [chatItems, setChatItems] = useState([]);
  const [activeItemId, setActiveItemId] = useState("");
  const [authorizationOpen, setAuthorizationOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [loadingContext, setLoadingContext] = useState(true);
  const [aiProvider, setAiProvider] = useState("openai");
  const [aiModel, setAiModel] = useState("gpt-5.4-mini");
  const [isRefining, setIsRefining] = useState(false);
  const [approvalRequest, setApprovalRequest] = useState(null);
  const [readyRequests, setReadyRequests] = useState([]);
  const [pendingRequestId, setPendingRequestId] = useState("");
  const [workflowBusy, setWorkflowBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function loadContext() {
      setLoadingContext(true);
      const [activeResult, routersResult, domainsResult, providersResult] = await Promise.all([
        getActiveRouter(),
        getAvailableRouters(),
        getConfigurationDomains(),
        getAiProviders()
      ]);
      if (cancelled) return;

      const routerList = Array.isArray(routersResult) ? routersResult : [];
      setRouters(routerList);
      setSelectedRouterId(activeResult?.router_id || routerList[0]?.router_id || "");

      const domainList = Array.isArray(domainsResult) ? domainsResult : [];
      setDomains(domainList);
      setSelectedDomain(domainList[0]?.value || "");

      const providerList = Array.isArray(providersResult?.providers) ? providersResult.providers : [];
      setAiProvider(providerList[0]?.value || "openai");
      setLoadingContext(false);
    }

    loadContext();
    listRequests({ ready: true }).then((result) => {
      if (!cancelled && Array.isArray(result)) setReadyRequests(result);
    });
    return () => { cancelled = true; };
  }, []);

  const selectedRouter = useMemo(
    () => routers.find((router) => router.router_id === selectedRouterId) || null,
    [routers, selectedRouterId]
  );

  const activeItem = useMemo(
    () => chatItems.find((item) => item.id === activeItemId) || null,
    [chatItems, activeItemId]
  );

  const activeGeneration = activeItem?.generationResult || null;
  const activeDeployment = activeItem?.deploymentResult || null;
  const isGenerating = chatItems.some((item) => item.status === "generating");
  const isDeploying = chatItems.some((item) => item.status === "deploying");
  const activeValidationFailed = isValidationFailed(activeGeneration);
  const activeApprovalCompleted = Boolean(activeDeployment);
  const canApproveActiveGeneration = Boolean(
    activeGeneration
      && activeGeneration.requires_authorization !== false
      && !activeValidationFailed
      && !activeApprovalCompleted
      && !isDeploying
      && !workflowBusy
      && !["blocked", "pending", "cancelled"].includes(activeGeneration.request_status)
  );

  async function submitRequest(event) {
    event.preventDefault();
    const textToSend = requestText.trim();
    setNotice("");

    if (!textToSend) {
      return;
    }

    const canRefine = Boolean(isRefining && activeItem?.generationResult);
    const targetId = canRefine ? activeItem.id : crypto.randomUUID();
    const nextMessages = canRefine ? [...activeItem.messages, textToSend] : [textToSend];

    if (canRefine) {
      const historyEntry = activeItem.generationResult
        ? {
            afterMessageIndex: Math.max(activeItem.messages.length - 1, 0),
            generationResult: activeItem.generationResult,
            deploymentResult: activeItem.deploymentResult,
            authorizationMessage: activeItem.authorizationMessage
          }
        : null;
      updateChatItem(targetId, {
        messages: nextMessages,
        history: historyEntry ? [...(activeItem.history || []), historyEntry] : activeItem.history || [],
        generationResult: null,
        deploymentResult: null,
        authorizationMessage: "",
        status: "generating"
      });
    } else {
      setChatItems((items) => [
        ...items,
        {
          id: targetId,
          messages: nextMessages,
          generationResult: null,
          deploymentResult: null,
          history: [],
          status: "generating"
        }
      ]);
    }

    setActiveItemId(targetId);
    setRequestText("");

    const result = await generateConfiguration({
      router_id: selectedRouter?.router_id,
      configuration_domain: selectedDomain || undefined,
      request_text: nextMessages[0],
      refinement_messages: nextMessages.slice(1),
      conversation_context: buildConversationContext(chatItems),
      ai_provider: aiProvider,
      ai_model: aiModel || undefined
    });

    if (!result || result.error) {
      updateChatItem(targetId, {
        status: "idle",
        generationResult: {
          operation_type: "app_help",
          request_type: "error",
          explanation: result?.error || "No response was received. Please try again.",
          requires_authorization: false
        }
      });
      setIsRefining(false);
      return;
    }

    updateChatItem(targetId, {
      generationResult: result,
      deploymentResult: null,
      status: "idle"
    });
    setIsRefining(false);
  }

  async function authorize(payload, generation = activeGeneration, item = activeItem) {
    if (!generation || !item) {
      return;
    }
    setNotice("");
    setAuthorizationOpen(false);
    setActiveItemId(item.id);
    setWorkflowBusy(true);

    const result = await authorizeDeployment({
      ...payload,
      generation_id: generation.generation_id
    });
    setWorkflowBusy(false);

    if (result?.error) {
      updateChatItem(item.id, {
        status: "idle",
        authorizationMessage: result.error || "Authorization failed. Router state was not collected."
      });
      setNotice(result.error || "Deployment authorization failed.");
      return;
    }
    const status = result.authorization_status;
    updateChatItem(item.id, { generationResult: { ...generation, request_status: status }, freshAuthorization: true });
    if (status === "requires_approval") {
      setApprovalRequest({
        itemId: item.id,
        request_id: generation.generation_id,
        original_request: item.messages.join("\n"),
        router_code: routers.find((row) => row.router_id === generation.router_id)?.router_code || generation.router_code,
        generated_commands: generation.generated_commands,
        explanation: generation.configuration_explanation,
        risk_level: generation.risk_base_level
      });
    }
  }

  async function sendAuthorized() {
    const { id, generationResult } = activeItem;
    const deletion = generationResult.generated_commands?.[1] || "";
    const network = deletion.match(/^delete service dhcp-server shared-network-name (\S+)$/);
    if (deletion === "delete service dhcp-server" &&
        !window.confirm("The last DHCP subnet will be removed. Remove the entire IPv4 DHCP service on this router?")) return;
    if (network && !window.confirm(`Remove the entire DHCP shared network ${network[1]} and its last subnet?`)) return;
    setNotice("");
    updateChatItem(id, { status: "deploying" });
    const result = await requestAction(generationResult.generation_id, "send");
    if (result?.error) {
      setNotice(result.message);
      updateChatItem(id, { status: "idle", freshAuthorization: false });
    } else {
      setReadyRequests((rows) => rows.filter((row) => row.request_id !== generationResult.generation_id));
      updateChatItem(id, { deploymentResult: result, status: "idle", freshAuthorization: false });
    }
  }

  useEffect(() => {
    if (!deploymentRequestId || loadingContext) return;
    setPendingRequestId(deploymentRequestId);
    onDeploymentRequestOpened();
  }, [deploymentRequestId, loadingContext, onDeploymentRequestOpened]);

  useEffect(() => {
    if (!pendingRequestId || loadingContext) return;
    let cancelled = false;
    getRequest(pendingRequestId).then((row) => {
      if (cancelled) return;
      setPendingRequestId("");
      resumeRequest(pendingRequestId, row);
    });
    return () => { cancelled = true; };

    function resumeRequest(id, row) {
      if (!row || row.error || row.sending_status !== "not_sent" || !["approved", "not_required"].includes(row.approval_status)) {
        setNotice(row?.message || "This request is no longer ready for deployment.");
        return;
      }
      const domain = row.operation_type === "current_state" ? null : row.configuration_domain;
      if (!routers.some((router) => router.router_id === row.router_id) ||
          (domain && !domains.some((option) => option.value === domain))) {
        setNotice("The saved router or configuration domain is unavailable. Check My Requests and try again.");
        return;
      }
      setNotice("");
      setIsRefining(false);
      setAuthorizationOpen(false);
      setChatItems((items) => {
        if (items.some((item) => item.id === id)) return items;
        return [...items, { id, messages: [row.original_request], status: "idle",
          generationResult: { generation_id: id, router_id: row.router_id, router_code: row.router_code, risk_base_level: row.risk_level,
            operation_type: row.operation_type === "current_state" ? "current_state_pending_authorization" : undefined,
            request_status: row.approval_status, generated_commands: row.generated_commands,
            configuration_explanation: row.explanation,
            validation_result: row.validation_result,
            validation_explanation: row.validation_explanation || "The validation explanation was not saved with this request.",
            risk_explanation: row.risk_explanation || "The risk explanation was not saved with this request.",
            precheck_explanation: row.operation_type === "current_state"
              ? "Authorize this request to collect current router state."
              : row.precheck_explanation || "The pre-generation check explanation was not saved with this request.",
            requires_authorization: true } }];
      });
      setSelectedRouterId(row.router_id);
      if (domain) setSelectedDomain(domain);
      setActiveItemId(id);
    }
  }, [pendingRequestId, loadingContext, routers, domains]);

  function cancelAuthorization() {
    setAuthorizationOpen(false);
    if (activeItem?.generationResult?.operation_type === "current_state_pending_authorization") {
      updateChatItem(activeItem.id, {
        authorizationMessage: "Authorization was cancelled. Current router state was not collected."
      });
    }
  }

  function updateChatItem(id, patch) {
    setChatItems((items) => items.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  }

  function clearSession() {
    setPendingRequestId("");
    setRequestText("");
    setChatItems([]);
    setActiveItemId("");
    setNotice("");
    setIsRefining(false);
    setAuthorizationOpen(false);
  }

  return (
    <div className="engineer-workspace">
      <section className="workspace-thread">
        <header className="workspace-header">
          <h1 className="page-title">Chat Workspace</h1>
          <p className="page-note">Generated configuration, validation, risk analysis, deployment results, and state snapshots appear here after processing.</p>
          {readyRequests.length > 0 && <label className="field mt-3 max-w-sm"><span>Requests ready to authorize and send</span>
            <select disabled={loadingContext || isDeploying || workflowBusy || isGenerating}
              value={pendingRequestId || (readyRequests.some((row) => row.request_id === activeItemId) ? activeItemId : "")}
              onChange={(e) => setPendingRequestId(e.target.value)}>
              <option value="" disabled>Choose a request</option>
              {readyRequests.map((row) => <option value={row.request_id} key={row.request_id}>{requestLabel(row.request_id)} · {row.router_code}</option>)}
            </select>
          </label>}
        </header>

        <div className="thread-scroll">
          {!chatItems.length && !notice && (
            <div className="empty-state">Enter a router configuration request or ask to show current router state.</div>
          )}

          {notice && <div className="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-700">{notice}</div>}

          {chatItems.map((item) => (
            <ChatTurn
              key={item.id}
              item={item}
              onSelect={() => setActiveItemId(item.id)}
              isActive={item.id === activeItemId}
            />
          ))}
        </div>

        <form className="compose-bar" onSubmit={submitRequest}>
          {pendingRequestId && <span role="status">Loading saved request...</span>}
          {!pendingRequestId && activeGeneration && activeGeneration.requires_authorization !== false && (
            <div className="compose-actions">
              {!activeItem.freshAuthorization && canApproveActiveGeneration &&
                <button className="btn btn-primary" type="button" onClick={() => setAuthorizationOpen(true)}>
                  {activeGeneration.request_status === "approved" ? "Confirm Password" : "Authorize"}
                </button>}
              {activeItem.freshAuthorization && ["approved", "not_required"].includes(activeGeneration.request_status) && !activeDeployment &&
                <button className="btn btn-primary" type="button" disabled={isDeploying || workflowBusy} onClick={sendAuthorized}>
                  {activeGeneration.operation_type === "current_state_pending_authorization" ? "Show Router State" : "Send Configuration"}
                </button>}
              <button className="btn" type="button" disabled={isDeploying || isGenerating} onClick={() => setIsRefining(true)}>Refine Prompt</button>
              <button className="btn btn-danger" type="button" disabled={isDeploying} onClick={clearSession}>Cancel</button>
              {activeValidationFailed && <span className="compose-warning">Validation failed. Resolve the reported conflict before approval.</span>}
              {activeGeneration.request_status === "blocked" && !activeValidationFailed && <span className="compose-warning">Critical or unassessed risk: sending is blocked.</span>}
              {activeGeneration.request_status === "pending" && <span className="compose-warning">Pending administrator review.</span>}
              {activeApprovalCompleted && <span className="compose-warning">Approval completed for this request.</span>}
            </div>
          )}

          {activeGeneration && activeGeneration.requires_authorization === false && (
            <div className="compose-actions">
              <button className="btn" type="button" disabled={isGenerating || isDeploying} onClick={() => setIsRefining(true)}>Refine Prompt</button>
              <button className="btn btn-danger" type="button" disabled={isDeploying} onClick={clearSession}>Clear Chat</button>
            </div>
          )}

          <div className="compose-input-row">
            <select className="compose-model" value={aiModel} onChange={(event) => setAiModel(event.target.value)} aria-label="AI model">
              <option value="gpt-5.4-mini">gpt-5.4-mini</option>
              <option value="gemma">gemma</option>
            </select>
            <input
              value={requestText}
              onChange={(event) => setRequestText(event.target.value)}
              placeholder={isRefining ? "Write refinement for the selected request..." : "Ask a networking question, request an example or describe a change..."}
              aria-label="Router configuration request"
            />
            <button className="send-button" type="submit" disabled={!requestText.trim() || loadingContext || pendingRequestId !== "" || isGenerating || isDeploying} title="Send request" aria-label="Send request">
              {isGenerating ? "Generating" : "Send"}
            </button>
          </div>
        </form>
      </section>

      <aside className="device-context">
        <h2>Device Context</h2>
        <ContextRow label="Selected Router">
          {loadingContext ? (
            <span>Loading routers...</span>
          ) : routers.length ? (
            <select value={selectedRouterId} onChange={(event) => setSelectedRouterId(event.target.value)}>
              {routers.map((router) => (
                <option key={router.router_id} value={router.router_id}>{router.router_code} {router.router_name ? `(${router.router_name})` : ""}</option>
              ))}
            </select>
          ) : (
            <span>No active router selected.</span>
          )}
        </ContextRow>
        <ContextRow label="Configuration Domain">
          {domains.length ? (
            <select value={selectedDomain} onChange={(event) => setSelectedDomain(event.target.value)}>
              {domains.map((domain) => (
                <option key={domain.value} value={domain.value}>{domain.label}</option>
              ))}
            </select>
          ) : (
            <span>No domains returned by backend.</span>
          )}
        </ContextRow>
        <ContextRow label="Risk Level" strong>
          {displayValue(activeGeneration?.risk_base_level, "Not calculated")}
        </ContextRow>
        <ContextRow label="Validation Status" strong>
          {displayValue(activeGeneration?.validation_result, "Not calculated")}
        </ContextRow>
        <ContextRow label="Authorization" danger>
          {workflowBusy ? "Authorizing" : activeDeployment || activeItem?.freshAuthorization && activeGeneration?.request_status === "not_required" ? "Authorized"
            : ["pending", "approved", "cancelled", "blocked", "requires_approval"].includes(activeGeneration?.request_status)
              ? statusLabel(activeGeneration.request_status) : activeGeneration ? "Awaiting authorization" : "Not started"}
        </ContextRow>
        <ContextRow label="Sending Result">
          {isDeploying ? "Sending" : displayValue(activeDeployment?.deployment_status, "Not sent")}
        </ContextRow>
        <ContextRow label="Verification Status">
          {isDeploying ? "Verifying" : displayValue(activeDeployment?.verification_status, "Not started")}
        </ContextRow>
      </aside>

      {authorizationOpen && (
        <DeploymentAuthorizationModal
          riskLevel={activeGeneration?.risk_base_level}
          authorizationType={activeGeneration?.operation_type === "current_state_pending_authorization" ? "state" : "deployment"}
          onCancel={cancelAuthorization}
          onAuthorize={authorize}
        />
      )}
      {approvalRequest && <ApprovalRequestModal row={approvalRequest} onClose={() => setApprovalRequest(null)}
        onSubmitted={() => {
          updateChatItem(approvalRequest.itemId, { generationResult: { ...activeGeneration, request_status: "pending" }, freshAuthorization: false });
          setApprovalRequest(null);
        }} />}
    </div>
  );
}

function ChatTurn({ item, onSelect, isActive }) {
  const historyByMessageIndex = (item.history || []).reduce((grouped, entry) => {
    const index = Number.isInteger(entry.afterMessageIndex) ? entry.afterMessageIndex : 0;
    grouped[index] = [...(grouped[index] || []), entry];
    return grouped;
  }, {});

  return (
    <section className={`chat-turn ${isActive ? "chat-turn-active" : ""}`} onClick={onSelect}>
      {item.messages.map((message, index) => (
        <div key={`${index}-${message}`}>
          <MessageBubble align="right" label={index === 0 ? "Network Engineer" : "Network Engineer Refinement"}>
            {message}
          </MessageBubble>
          {(historyByMessageIndex[index] || []).map((entry, historyIndex) => (
            <div key={`history-${index}-${historyIndex}`}>
              {entry.generationResult && (
                <GenerationOutput
                  result={entry.generationResult}
                  authorizationMessage={entry.authorizationMessage}
                />
              )}
              {entry.deploymentResult && <DeploymentOutput result={entry.deploymentResult} />}
            </div>
          ))}
        </div>
      ))}

      {item.status === "generating" && (
        <MessageBubble label="Assistant">
          <div className="generation-status">
            <span className="generation-dot" aria-hidden="true" />
            <span>Processing your message...</span>
          </div>
        </MessageBubble>
      )}

      {item.generationResult && (
        <GenerationOutput
          result={item.generationResult}
          authorizationMessage={item.authorizationMessage}
        />
      )}

      {item.status === "deploying" && (
        <MessageBubble label="Assistant">
          <div className="generation-status">
            <span className="generation-dot" aria-hidden="true" />
            <span>
              {item.generationResult?.operation_type === "current_state_pending_authorization"
                ? "Authorization accepted. Collecting current router state with read-only commands..."
                : "Authorization accepted. Sending commands, collecting post-deployment state, and verifying the result..."}
            </span>
          </div>
        </MessageBubble>
      )}

      {item.deploymentResult && <DeploymentOutput result={item.deploymentResult} />}
    </section>
  );
}

function buildConversationContext(items) {
  return (items || []).slice(-6).flatMap((item) => {
    const historyByMessageIndex = (item.history || []).reduce((grouped, entry) => {
      const index = Number.isInteger(entry.afterMessageIndex) ? entry.afterMessageIndex : 0;
      grouped[index] = [...(grouped[index] || []), entry];
      return grouped;
    }, {});
    const entries = [];
    (item.messages || []).forEach((message, index) => {
      entries.push({
        role: "user",
        text: message,
        message_type: index === 0 ? "request" : "refinement"
      });
      (historyByMessageIndex[index] || []).forEach((entry) => {
        if (entry.generationResult) {
          entries.push(assistantContextEntry(entry.generationResult));
        }
      });
    });
    if (item.generationResult) {
      entries.push(assistantContextEntry(item.generationResult));
    }
    return entries;
  });
}

function assistantContextEntry(result) {
  return {
    role: "assistant",
    text: result.explanation || result.configuration_explanation || result.selected_policy || "",
    operation_type: result.request_type || result.operation_type || "configuration_generation",
    intent_type: result.intent_type || "",
    selected_policy: result.selected_policy || ""
  };
}

function GenerationOutput({ result, authorizationMessage }) {
  const isCurrentState = result.operation_type === "current_state";
  const isCurrentStatePending = result.operation_type === "current_state_pending_authorization";
  const isAppHelp = result.operation_type === "app_help";
  return (
    <>
      <MessageBubble label="Assistant">
        {isAppHelp ? (
          <p className="whitespace-pre-line">{displayValue(result.explanation, "I can help with router state, configuration generation, validation, approval, deployment, and verification.")}</p>
        ) : isCurrentStatePending ? (
          <p>Authorization is required before current router state details are collected and displayed.</p>
        ) : isCurrentState ? (
          <p>Current router state collected. Review the returned operational state below.</p>
        ) : (
          <>
            <p>Configuration generated for <strong>{displayPolicyName(result)}</strong>. Review the rendered commands before deployment.</p>
            <CommandBlock commands={result.generated_commands || []} />
          </>
        )}
      </MessageBubble>

      {!isAppHelp && !isCurrentState && !isCurrentStatePending && (
        <>
          <section className="risk-panel">
            <strong>Configuration Explanation</strong>
            <p className="mt-2 whitespace-pre-line">{displayValue(result.configuration_explanation || result.explanation, "Not returned")}</p>
          </section>
          <section className="risk-panel">
            <strong>Validation & Risk Summary</strong>
            {isValidationFailed(result) && (
              <p className="validation-failure-note">
                Approval is disabled because pre-generation validation failed: {shortValidationReason(result)}
              </p>
            )}
            <ul>
              <li><span>Validation:</span> {displayValue(result.validation_result, "Not returned")}</li>
              <li><p className="mt-1 whitespace-pre-line">{displayValue(result.validation_explanation, "Not returned")}</p></li>
              <li><span>Risk:</span> {displayValue(result.risk_base_level, "Not returned")}</li>
              <li><p className="mt-1 whitespace-pre-line">{displayValue(result.risk_explanation || result.risk_summary, "Not returned")}</p></li>
            </ul>
          </section>
        </>
      )}

      {!isAppHelp && <section className="risk-panel">
        <strong>{isCurrentStatePending ? "Authorization Required" : isCurrentState ? "Current Router State" : "Pre-Generation State Check"}</strong>
        <p className="mt-2 whitespace-pre-line">{displayValue(result.precheck_explanation, "Not returned")}</p>
        {isCurrentStatePending && authorizationMessage && <p className="authorization-message">{authorizationMessage}</p>}
        {!isCurrentStatePending && (
          <VerificationDetails
            result={{
              verification_commands: result.precheck_commands || [],
              verification_command_details: result.precheck_command_details || [],
              verification_command_outputs: result.precheck_command_outputs || {}
            }}
            title={isCurrentState ? "Current State Commands and Output" : "Pre-Generation Commands and Output"}
          />
        )}
      </section>}
    </>
  );
}

function displayPolicyName(result) {
  const intentType = String(result?.intent_type || "").toLowerCase();
  const policyName = displayValue(result?.selected_policy, "selected policy");
  const readableDeleteNames = {
    delete_create_vlan_subinterface_configuration: "Delete VLAN subinterface",
    delete_add_static_route_configuration: "Delete static route",
    delete_add_default_route_configuration: "Delete default route",
    delete_add_source_nat_masquerade_configuration: "Delete source NAT rule"
  };
  return readableDeleteNames[intentType] || policyName;
}
function isValidationFailed(result) {
  if (!result) {
    return false;
  }
  if (result.state_validation_result?.passed === false) {
    return true;
  }
  return String(result.validation_result || "").trim().toLowerCase().startsWith("failed");
}

function shortValidationReason(result) {
  return (
    result?.state_validation_result?.message
    || String(result?.validation_result || "").replace(/^Failed:\s*/i, "")
    || "pre-generation validation did not pass."
  );
}

function DeploymentOutput({ result }) {
  const isCurrentState = result.operation_type === "current_state";
  return (
    <section className="risk-panel">
      <strong>{isCurrentState ? "Authorized Current Router State" : "Post-Deployment Result"}</strong>
      <ul>
        {result.deployment_status === "unverified" && (
          <li role="alert"><strong>Change not confirmed. Check the router before retrying.</strong></li>
        )}
        {!isCurrentState && <li><span>Deployment:</span> {displayValue(result.deployment_status)}</li>}
        {!isCurrentState && <li><span>Verification:</span> {displayValue(result.verification_status)}</li>}
        <li><span>Checked Sections:</span> {displayValue((result.checked_state_sections || []).join(", "))}</li>
        <li className="whitespace-pre-line"><span>Summary:</span> {displayValue(result.verification_summary)}</li>
      </ul>
      {result.final_explanation && (
        <p className="mt-3 whitespace-pre-line">{result.final_explanation}</p>
      )}
      {isCurrentState && result.precheck_ai_extraction_notes && (
        <p>AI extraction: {result.precheck_ai_extraction_notes}</p>
      )}
      <PostStateEvidence evidence={result.post_state_evidence} />
      <VerificationDetails result={result} />
    </section>
  );
}

function MessageBubble({ label, align = "left", children }) {
  return (
    <article className={`message-row ${align === "right" ? "message-row-right" : ""}`}>
      <div className="message-meta">{label}</div>
      <div className="message-bubble">{children}</div>
    </article>
  );
}

function CommandBlock({ commands }) {
  return (
    <pre className="command-block">{commands.length ? commands.join("\n") : "No commands returned by backend."}</pre>
  );
}

function VerificationDetails({ result, title = "Verification Commands and Output" }) {
  const verificationCommands = (result.verification_commands || []).filter(isUserVisibleStateCommand);
  const verificationCommandDetails = commandDetailsByText(result.verification_command_details || []);
  const verificationOutputs = filterUserVisibleOutputs(result.verification_command_outputs || {});
  const hasVerificationDetails = Boolean(verificationCommands.length || Object.keys(verificationOutputs).length);

  if (!hasVerificationDetails) {
    return null;
  }

  return (
    <div className="verification-details">
      <div>
        <strong>{title}</strong>
        {verificationCommands.length > 0 && <CommandBlock commands={verificationCommands} />}
        <OutputMap outputs={verificationOutputs} commandDetails={verificationCommandDetails} />
      </div>
    </div>
  );
}

function OutputMap({ outputs, commandDetails = {} }) {
  const entries = Object.entries(outputs || {}).filter(([command]) => command !== "__full_session__" && isUserVisibleStateCommand(command));
  if (!entries.length) {
    return <p className="mt-2 text-sm text-slate-500">No command output returned.</p>;
  }
  return (
    <div className="output-list">
      {entries.map(([command, output]) => (
        <div className="output-item" key={command}>
          <p className="output-command">{command}</p>
          {commandDetails[command]?.description && (
            <p className="output-description">{commandDetails[command].description}</p>
          )}
          <pre className="command-block">{String(output || "No output returned.")}</pre>
        </div>
      ))}
    </div>
  );
}

function PostStateEvidence({ evidence }) {
  if (!evidence) {
    return null;
  }
  const expected = arrayDisplay(evidence.expected_values);
  const matched = arrayDisplay(evidence.matched_values);
  const hasEvidence = expected || matched || evidence.state_summary || evidence.router_status || evidence.ai_extraction_status;
  if (!hasEvidence) {
    return null;
  }
  return (
    <div className="post-state-evidence">
      <strong>Post-State Evidence</strong>
      <ul>
        {expected && <li><span>Expected:</span> {expected}</li>}
        {matched && <li><span>Found:</span> {matched}</li>}
        {evidence.expected_post_state && <li><span>Expected State:</span> {displayValue(evidence.expected_post_state)}</li>}
        {evidence.ai_extraction_status && <li><span>AI Extraction:</span> {evidence.ai_extraction_status === "not_available"
          ? evidence.ai_extraction_notes || "Unavailable"
          : displayValue(evidence.ai_extraction_status)}</li>}
        {evidence.state_summary && <li><span>State Summary:</span> {displayValue(evidence.state_summary)}</li>}
        {evidence.router_status && <li><span>Collection:</span> {displayValue(evidence.router_status)}</li>}
      </ul>
    </div>
  );
}

function arrayDisplay(values) {
  if (!Array.isArray(values) || !values.length) {
    return "";
  }
  return values.join(", ");
}

function commandDetailsByText(details) {
  return Object.fromEntries(
    (details || [])
      .filter((detail) => isUserVisibleStateCommand(detail.command_text))
      .map((detail) => [detail.command_text, detail])
  );
}

function isUserVisibleStateCommand(command) {
  const normalized = String(command || "").trim().toLowerCase();
  if (!normalized) {
    return false;
  }
  if (normalized === "__full_session__") {
    return false;
  }
  if (normalized.includes("show configuration commands") && !normalized.includes("match")) {
    return false;
  }
  if (normalized.includes("show configuration json")) {
    return false;
  }
  return true;
}

function filterUserVisibleOutputs(outputs) {
  return Object.fromEntries(
    Object.entries(outputs || {}).filter(([command]) => isUserVisibleStateCommand(command))
  );
}

function ContextRow({ label, children, strong, danger }) {
  return (
    <div className="context-row">
      <span>{label}</span>
      <div className={`${strong ? "context-strong" : ""} ${danger ? "context-danger" : ""}`}>{children}</div>
    </div>
  );
}
