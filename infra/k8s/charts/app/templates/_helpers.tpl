{{/*
Shared template helpers for the app chart (#58).
*/}}

{{/* Resource name: the release name (e.g. "api"), at most 63 characters. */}}
{{- define "app.fullname" -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/* Labels used to select this component's pods; they never change. */}}
{{- define "app.selectorLabels" -}}
app.kubernetes.io/name: {{ include "app.fullname" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{/* Labels on every resource: the selector labels plus chart and version. */}}
{{- define "app.labels" -}}
{{ include "app.selectorLabels" . }}
app.kubernetes.io/component: {{ .Values.component | default .Release.Name }}
app.kubernetes.io/part-of: edurima
app.kubernetes.io/version: {{ .Values.image.tag | default .Chart.AppVersion | trunc 63 | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{/*
Image reference. A digest, when given, pins the exact image (tags can move);
the tag is required either way so humans can read which commit runs.
*/}}
{{- define "app.image" -}}
{{- $tag := required "image.tag is required (the commit SHA)" .Values.image.tag -}}
{{- if .Values.image.digest -}}
{{- printf "%s:%s@%s" .Values.image.repository $tag .Values.image.digest -}}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository $tag -}}
{{- end -}}
{{- end -}}

{{/* Service account name: the release's own, or an existing one. */}}
{{- define "app.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- include "app.fullname" . -}}
{{- else -}}
{{- .Values.serviceAccount.name | default "default" -}}
{{- end -}}
{{- end -}}

{{/*
Pod-level settings shared by the Deployment and the migration Job: image pull
secrets, service account, security context and scheduling.
*/}}
{{- define "app.podCommon" -}}
{{- with .Values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.priorityClassName }}
priorityClassName: {{ . }}
{{- end }}
serviceAccountName: {{ include "app.serviceAccountName" . }}
automountServiceAccountToken: {{ .Values.serviceAccount.automountToken }}
securityContext:
  {{- toYaml .Values.podSecurityContext | nindent 2 }}
{{- with .Values.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end -}}

{{/*
Environment for the container: plain settings from the ConfigMap, secrets
from existing Secrets (sealed with Sealed Secrets, #54; never in values).
*/}}
{{- define "app.envFrom" -}}
envFrom:
  {{- if .Values.env }}
  - configMapRef:
      name: {{ include "app.fullname" . }}
  {{- end }}
  {{- range .Values.envFromSecrets }}
  - secretRef:
      name: {{ . }}
  {{- end }}
{{- end -}}

{{/* Writable scratch folders on a read-only root filesystem. */}}
{{- define "app.volumeMounts" -}}
{{- range $i, $dir := .Values.writableDirs }}
- name: scratch-{{ $i }}
  mountPath: {{ $dir }}
{{- end }}
{{- end -}}

{{- define "app.volumes" -}}
{{- range $i, $dir := .Values.writableDirs }}
- name: scratch-{{ $i }}
  emptyDir:
    sizeLimit: {{ $.Values.writableDirSizeLimit }}
{{- end }}
{{- end -}}
