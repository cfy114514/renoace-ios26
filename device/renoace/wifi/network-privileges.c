/* Included in sweet_amfi.c; use the validated main executable's entitlements. */
static int
pclm10_network_priv_grant(int priv)
{
	const char *entitlement;
	switch (priv) {
	case PRIV_NET_PRIVILEGED_SOCKET_DELEGATE:
		entitlement = "com.apple.private.network.socket-delegate";
		break;
	case PRIV_NET_VALIDATED_RESOLVER:
		entitlement = "com.apple.private.validated-resolver";
		break;
	default:
		return EPERM;
	}
	proc_t process = current_proc();
	return csproc_get_platform_binary(process) &&
	       sweet_entitlements_bool(sweet_proc_entitlements(process), entitlement) ? 0 : EPERM;
}
