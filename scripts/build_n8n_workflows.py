import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "n8n"
AUTH = {"name": "Authorization", "value": "={{'Bearer ' + $env.API_AUTH_TOKEN}}"}

def node(name, kind, version, position, params, **extra):
    return {"parameters": params, "id": name.lower().replace(" ", "-"), "name": name, "type": kind, "typeVersion": version, "position": position, **extra}

def http(name, method, path, position, body=None, headers=None, **extra):
    url = path if path.startswith("={{") else "={{($env.API_BASE_URL || 'http://api:8000') + " + json.dumps(path) + "}}"
    p={"method":method,"url":url,"sendHeaders":True,"headerParameters":{"parameters":[AUTH]},"options":{"response":{"response":{"neverError":False}}}}
    if body is not None:
        p["sendBody"]=True; p["contentType"]="json"; p["specifyBody"]="json"; p["jsonBody"]=body
    if headers: p["headerParameters"]["parameters"].extend(headers)
    p.update(extra)
    return node(name,"n8n-nodes-base.httpRequest",4.2,position,p)

def workflow(name, nodes, connections, active=False):
    return {"name":name,"nodes":nodes,"connections":connections,"active":active,"settings":{"executionOrder":"v1","saveExecutionProgress":True},"versionId":""}

def save(filename, data):
    (OUT/filename).write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")

# A: file upload webhook expects multipart binary property `data` and JSON/body `supplier_id`.
trigger=node("Supplier Upload Webhook","n8n-nodes-base.webhook",2,[0,0],{"httpMethod":"POST","path":"supplier-stock-import","responseMode":"onReceived","authentication":"headerAuth","options":{"binaryData":True}})
imp=http("Import CSV/XLSX","POST", "={{($env.API_BASE_URL || 'http://api:8000') + '/api/suppliers/' + $json.body.supplier_id + '/import'}}",[260,0],None,sendBody=True,contentType="multipart-form-data",bodyParameters={"parameters":[{"parameterType":"formBinaryData","name":"file","inputDataFieldName":"data"}]})
recon=http("Run reconciliation","POST","={{($env.API_BASE_URL || 'http://api:8000') + '/api/suppliers/' + $('Supplier Upload Webhook').item.json.body.supplier_id + '/reconcile'}}",[520,0])
save("supplier_data_import.json",workflow("Supplier Stock - Supplier Data Import",[trigger,imp,recon],{"Supplier Upload Webhook":{"main":[[{"node":"Import CSV/XLSX","type":"main","index":0}]]},"Import CSV/XLSX":{"main":[[{"node":"Run reconciliation","type":"main","index":0}]]}}))

# B: sync first, load configured suppliers and fan out reconciliation requests.
manual=node("Manual Run","n8n-nodes-base.manualTrigger",1,[0,0],{})
sched=node("Every 6 Hours","n8n-nodes-base.scheduleTrigger",1.2,[0,160],{"rule":{"interval":[{"field":"hours","hoursInterval":6}]}})
sync=http("Fetch Shopify products and inventory","POST","/api/shopify/sync",[260,50])
getsup=http("Get suppliers","GET","/api/suppliers",[500,50])
code=node("Create reconciliation requests","n8n-nodes-base.code",2,[740,50],{"jsCode":"const rows = $input.all().flatMap(({json}) => Array.isArray(json) ? json : (Array.isArray(json.data) ? json.data : [json])); return rows.filter(s => s.id).map(s => ({json:{supplier_id:s.id, url:`${$env.API_BASE_URL || 'http://api:8000'}/api/suppliers/${s.id}/reconcile`}}));"})
rec=http("Reconcile supplier","POST","={{$json.url}}",[980,50])
save("shopify_reconciliation.json",workflow("Supplier Stock - Shopify Reconciliation",[manual,sched,sync,getsup,code,rec],{"Manual Run":{"main":[[{"node":"Fetch Shopify products and inventory","type":"main","index":0}]]},"Every 6 Hours":{"main":[[{"node":"Fetch Shopify products and inventory","type":"main","index":0}]]},"Fetch Shopify products and inventory":{"main":[[{"node":"Get suppliers","type":"main","index":0}]]},"Get suppliers":{"main":[[{"node":"Create reconciliation requests","type":"main","index":0}]]},"Create reconciliation requests":{"main":[[{"node":"Reconcile supplier","type":"main","index":0}]]}}))

# C: fetch approved rows (review happens in Dashboard), preview by default.
manual=node("Manual Run","n8n-nodes-base.manualTrigger",1,[0,0],{})
sched=node("Every 15 Minutes","n8n-nodes-base.scheduleTrigger",1.2,[0,160],{"rule":{"interval":[{"field":"minutes","minutesInterval":15}]}})
apply=http("Apply approved changes - DRY RUN","POST","/api/approvals/apply?dry_run=true",[300,70])
save("approval_inventory_update.json",workflow("Supplier Stock - Approval and Inventory Update",[manual,sched,apply],{"Manual Run":{"main":[[{"node":"Apply approved changes - DRY RUN","type":"main","index":0}]]},"Every 15 Minutes":{"main":[[{"node":"Apply approved changes - DRY RUN","type":"main","index":0}]]}}))

# D: Shopify orders are fetched and checked during supplier reconciliation when connected.
manual=node("Manual Run","n8n-nodes-base.manualTrigger",1,[0,0],{})
sched=node("Every 2 Hours","n8n-nodes-base.scheduleTrigger",1.2,[0,160],{"rule":{"interval":[{"field":"hours","hoursInterval":2}]}})
sync=http("Refresh Shopify inventory snapshot","POST","/api/shopify/sync",[250,70])
getsup=http("Get suppliers","GET","/api/suppliers",[500,70])
code=node("Build supplier checks","n8n-nodes-base.code",2,[750,70],{"jsCode":"const rows = $input.all().flatMap(({json}) => Array.isArray(json) ? json : (Array.isArray(json.data) ? json.data : [json])); return rows.filter(s => s.id).map(s => ({json:{url:`${$env.API_BASE_URL || 'http://api:8000'}/api/suppliers/${s.id}/reconcile`}}));"})
rec=http("Check paid unfulfilled orders","POST","={{$json.url}}",[1000,70])
save("paid_order_check.json",workflow("Supplier Stock - Paid Order Fulfilment Check",[manual,sched,sync,getsup,code,rec],{"Manual Run":{"main":[[{"node":"Refresh Shopify inventory snapshot","type":"main","index":0}]]},"Every 2 Hours":{"main":[[{"node":"Refresh Shopify inventory snapshot","type":"main","index":0}]]},"Refresh Shopify inventory snapshot":{"main":[[{"node":"Get suppliers","type":"main","index":0}]]},"Get suppliers":{"main":[[{"node":"Build supplier checks","type":"main","index":0}]]},"Build supplier checks":{"main":[[{"node":"Check paid unfulfilled orders","type":"main","index":0}]]}}))

# E: aggregate status and send through configured email credential.
manual=node("Manual Run","n8n-nodes-base.manualTrigger",1,[0,0],{})
sched=node("Daily at 08:00","n8n-nodes-base.scheduleTrigger",1.2,[0,160],{"rule":{"interval":[{"field":"days","daysInterval":1,"triggerAtHour":8}]}})
summary=http("Get daily summary","GET","/api/overview",[260,70])
email_text="={{'Supplier reconciliation daily summary\\n\\nSuccessful imports: ' + $json.successful_imports + '\\nProducts checked (last run): ' + $json.products_checked_last_run + '\\nInventory discrepancies: ' + $json.inventory_discrepancies + '\\nSupplier price changes: ' + $json.price_changes + '\\nOpen exceptions: ' + $json.open_exceptions + '\\nPending approvals: ' + $json.pending_approvals + '\\nFailed Shopify updates: ' + $json.failed_updates + '\\nPotential paid-order risks: ' + $json.unfulfillable_paid_orders + '\\nLast supplier import: ' + ($json.last_sync || 'none')}}"
email=node("Email summary - configure SMTP","n8n-nodes-base.emailSend",2.1,[530,70],{"fromEmail":"={{$env.EMAIL_FROM}}","toEmail":"={{$env.EMAIL_TO}}","subject":"Supplier stock reconciliation daily summary","emailFormat":"text","text":email_text})
save("daily_summary.json",workflow("Supplier Stock - Daily Summary",[manual,sched,summary,email],{"Manual Run":{"main":[[{"node":"Get daily summary","type":"main","index":0}]]},"Daily at 08:00":{"main":[[{"node":"Get daily summary","type":"main","index":0}]]},"Get daily summary":{"main":[[{"node":"Email summary - configure SMTP","type":"main","index":0}]]}}))
print("Generated five importable n8n workflow exports.")
