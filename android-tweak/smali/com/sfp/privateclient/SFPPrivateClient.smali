.class public Lcom/sfp/privateclient/SFPPrivateClient;
.super Ljava/lang/Object;

.field public static final DEFAULT_SERVER_URL:Ljava/lang/String; = "http://127.0.0.1:80"

.field private static final PREF_NAME:Ljava/lang/String; = "sfp_private_prefs"
.field private static final KEY_SERVER_URL:Ljava/lang/String; = "server_url"
.field private static final KEY_AUTH_TOKEN:Ljava/lang/String; = "auth_token"
.field private static final KEY_GC_ID:Ljava/lang/String; = "gc_player_id"
.field private static final KEY_USERNAME:Ljava/lang/String; = "username"
.field private static final KEY_DISPLAY_NAME:Ljava/lang/String; = "display_name"
.field private static final KEY_POINTS:Ljava/lang/String; = "playtime_points"
.field private static final KEY_PPM:Ljava/lang/String; = "points_per_minute"

.field public static volatile sServerUrl:Ljava/lang/String; = "http://127.0.0.1:80"
.field public static volatile sAuthToken:Ljava/lang/String; = ""
.field public static volatile sGcPlayerId:Ljava/lang/String; = ""
.field public static volatile sUsername:Ljava/lang/String; = ""
.field public static volatile sDisplayName:Ljava/lang/String; = ""
.field public static volatile sPoints:I = 0
.field public static volatile sPpm:I = 10
.field public static volatile sFriendCount:I = 0

.field public static volatile sHudStatus:Ljava/lang/String; = ""
.field public static volatile sHudStatusUntilMs:J = 0L

.field public static sPrefsLoaded:Z = false
.field public static sCurrentActivity:Ljava/lang/ref/WeakReference;
.field public static sHudPill:Landroid/widget/TextView;
.field public static sHandler:Landroid/os/Handler;
.field public static sHeartbeatRunnable:Ljava/lang/Runnable;
.field public static sHeartbeatRunning:Z = false
.field public static sPendingLoginWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
.field public static sPendingLoginCallback:J = 0L

.method static constructor <clinit>()V
    .locals 2

    new-instance v0, Landroid/os/Handler;
    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;
    move-result-object v1
    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;

    return-void
.end method

.method public constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public static ensurePrefsLoaded(Landroid/content/Context;)V
    .locals 3

    if-nez p0, :cond_has_ctx
    return-void

    :cond_has_ctx
    sget-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sPrefsLoaded:Z
    if-eqz v0, :cond_load
    return-void

    :cond_load
    const-string v0, "sfp_private_prefs"
    const/4 v1, 0x0
    invoke-virtual {p0, v0, v1}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v0

    const-string v1, "server_url"
    const-string v2, "http://127.0.0.1:80"
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->normalizeServerUrl(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;

    const-string v1, "auth_token"
    const-string v2, ""
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;

    const-string v1, "gc_player_id"
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;

    const-string v1, "username"
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;

    const-string v1, "display_name"
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getString(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sDisplayName:Ljava/lang/String;

    const-string v1, "playtime_points"
    const/4 v2, 0x0
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I

    const-string v1, "points_per_minute"
    const/16 v2, 0xa
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPpm:I

    const/4 v0, 0x1
    sput-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sPrefsLoaded:Z
    return-void
.end method

.method public static persistPrefs(Landroid/content/Context;)V
    .locals 2

    if-nez p0, :cond_ok
    return-void

    :cond_ok
    const-string v0, "sfp_private_prefs"
    const/4 v1, 0x0
    invoke-virtual {p0, v0, v1}, Landroid/content/Context;->getSharedPreferences(Ljava/lang/String;I)Landroid/content/SharedPreferences;
    move-result-object v0
    invoke-interface {v0}, Landroid/content/SharedPreferences;->edit()Landroid/content/SharedPreferences$Editor;
    move-result-object v0

    const-string v1, "server_url"
    sget-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    const-string v1, "auth_token"
    sget-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    const-string v1, "gc_player_id"
    sget-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    const-string v1, "username"
    sget-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    const-string v1, "display_name"
    sget-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sDisplayName:Ljava/lang/String;
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putString(Ljava/lang/String;Ljava/lang/String;)Landroid/content/SharedPreferences$Editor;

    const-string v1, "playtime_points"
    sget p0, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putInt(Ljava/lang/String;I)Landroid/content/SharedPreferences$Editor;

    const-string v1, "points_per_minute"
    sget p0, Lcom/sfp/privateclient/SFPPrivateClient;->sPpm:I
    invoke-interface {v0, v1, p0}, Landroid/content/SharedPreferences$Editor;->putInt(Ljava/lang/String;I)Landroid/content/SharedPreferences$Editor;

    invoke-interface {v0}, Landroid/content/SharedPreferences$Editor;->apply()V
    return-void
.end method

.method public static normalizeServerUrl(Ljava/lang/String;)Ljava/lang/String;
    .locals 3

    if-nez p0, :cond_trim
    const-string p0, "http://127.0.0.1:80"

    :cond_trim
    invoke-virtual {p0}, Ljava/lang/String;->trim()Ljava/lang/String;
    move-result-object v0

    :goto_slash
    const-string v1, "/"
    invoke-virtual {v0, v1}, Ljava/lang/String;->endsWith(Ljava/lang/String;)Z
    move-result v1
    if-eqz v1, :cond_no_slash
    invoke-virtual {v0}, Ljava/lang/String;->length()I
    move-result v1
    const/4 v2, 0x0
    add-int/lit8 v1, v1, -0x1
    invoke-virtual {v0, v2, v1}, Ljava/lang/String;->substring(II)Ljava/lang/String;
    move-result-object v0
    goto :goto_slash

    :cond_no_slash
    invoke-virtual {v0}, Ljava/lang/String;->length()I
    move-result v1
    if-nez v1, :cond_scheme
    const-string v0, "http://127.0.0.1:80"

    :cond_scheme
    const-string v1, "http://"
    invoke-virtual {v0, v1}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v2
    if-nez v2, :cond_done
    const-string v2, "https://"
    invoke-virtual {v0, v2}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v2
    if-nez v2, :cond_done
    new-instance v2, Ljava/lang/StringBuilder;
    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0

    :cond_done
    return-object v0
.end method

.method public static getActiveActivity()Landroid/app/Activity;
    .locals 1

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sCurrentActivity:Ljava/lang/ref/WeakReference;
    if-eqz v0, :cond_null
    invoke-virtual {v0}, Ljava/lang/ref/WeakReference;->get()Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Landroid/app/Activity;
    return-object v0

    :cond_null
    const/4 v0, 0x0
    return-object v0
.end method

.method private static isTargetEADomain(Ljava/lang/String;)Z
    .locals 2

    if-nez p0, :cond_lower
    const/4 v0, 0x0
    return v0

    :cond_lower
    sget-object v0, Ljava/util/Locale;->US:Ljava/util/Locale;
    invoke-virtual {p0, v0}, Ljava/lang/String;->toLowerCase(Ljava/util/Locale;)Ljava/lang/String;
    move-result-object p0

    const-string v0, "cloudcell.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "eamobile.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "firemonkeys.akamaized.net"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "eamobile-a.akamaihd.net"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "tnt-ea.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "firemonkeys.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "synergy"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "ea-mct-live.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "glulive.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "popcap.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_yes

    const-string v0, "ea.com"
    invoke-virtual {p0, v0}, Ljava/lang/String;->endsWith(Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :cond_no

    :cond_yes
    const/4 v0, 0x1
    return v0

    :cond_no
    const/4 v0, 0x0
    return v0
.end method

.method private static maybeUpdateStatusForPath(Ljava/lang/String;)V
    .locals 2

    if-nez p0, :cond_chk
    return-void

    :cond_chk
    const-string v0, "/sfp/live/"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_dlc
    const-string v0, "/fm-0036/"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-eqz v0, :cond_cs_up

    :cond_dlc
    const-string v0, "DLC Check..."
    const/16 v1, 0xdac
    invoke-static {v0, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->setTransientStatus(Ljava/lang/String;I)V
    return-void

    :cond_cs_up
    const-string v0, "/cloudsave/upload/"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-eqz v0, :cond_cs_dl
    const-string v0, "Cloud Saving..."
    const/16 v1, 0xfa0
    invoke-static {v0, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->setTransientStatus(Ljava/lang/String;I)V
    return-void

    :cond_cs_dl
    const-string v0, "/cloudsave/download/"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-eqz v0, :cond_sync
    const-string v0, "legacy_p"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-nez v0, :cond_sync
    const-string v0, "Cloud Loading..."
    const/16 v1, 0xbb8
    invoke-static {v0, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->setTransientStatus(Ljava/lang/String;I)V
    return-void

    :cond_sync
    const-string v0, "/CC_Sync.php"
    invoke-virtual {p0, v0}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v0
    if-eqz v0, :cond_ret
    const-string v0, "Syncing..."
    const/16 v1, 0x9c4
    invoke-static {v0, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->setTransientStatus(Ljava/lang/String;I)V

    :cond_ret
    return-void
.end method

.method public static rewriteUrl(Ljava/lang/String;)Ljava/lang/String;
    .locals 5

    if-nez p0, :cond_try
    const/4 v0, 0x0
    return-object v0

    :cond_try
    :try_start_0
    new-instance v0, Ljava/net/URL;
    invoke-direct {v0, p0}, Ljava/net/URL;-><init>(Ljava/lang/String;)V

    invoke-virtual {v0}, Ljava/net/URL;->getHost()Ljava/lang/String;
    move-result-object v1
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->isTargetEADomain(Ljava/lang/String;)Z
    move-result v1
    if-nez v1, :cond_rewrite
    return-object p0

    :cond_rewrite
    invoke-virtual {v0}, Ljava/net/URL;->getFile()Ljava/lang/String;
    move-result-object v1
    if-nez v1, :cond_has_file
    const-string v1, ""

    :cond_has_file
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->maybeUpdateStatusForPath(Ljava/lang/String;)V

    sget-object v2, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-static {v2}, Lcom/sfp/privateclient/SFPPrivateClient;->normalizeServerUrl(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v2

    const-string v3, "/"
    invoke-virtual {v1, v3}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v4
    if-nez v4, :cond_cat
    new-instance v4, Ljava/lang/StringBuilder;
    invoke-direct {v4}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v4, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    return-object v0

    :cond_cat
    new-instance v3, Ljava/lang/StringBuilder;
    invoke-direct {v3}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v3, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v3, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v3}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    return-object v0

    :catch_0
    return-object p0
.end method

.method public static rewriteURLObj(Ljava/net/URL;)Ljava/net/URL;
    .locals 3

    if-nez p0, :cond_try
    const/4 v0, 0x0
    return-object v0

    :cond_try
    :try_start_0
    invoke-virtual {p0}, Ljava/net/URL;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->rewriteUrl(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :cond_new
    return-object p0

    :cond_new
    new-instance v0, Ljava/net/URL;
    invoke-direct {v0, v1}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    return-object v0

    :catch_0
    return-object p0
.end method

.method public static setTransientStatus(Ljava/lang/String;I)V
    .locals 4

    sput-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sHudStatus:Ljava/lang/String;
    invoke-static {}, Landroid/os/SystemClock;->uptimeMillis()J
    move-result-wide v0
    int-to-long v2, p1
    add-long/2addr v0, v2
    sput-wide v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHudStatusUntilMs:J
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->refreshHudPill()V

    return-void
.end method

.method public static refreshHudPill()V
    .locals 2

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    new-instance v1, Lcom/sfp/privateclient/SFPPrivateClient$3;
    invoke-direct {v1}, Lcom/sfp/privateclient/SFPPrivateClient$3;-><init>()V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method

.method public static onActivityResume(Landroid/app/Activity;)V
    .locals 4

    if-nez p0, :cond_ok
    return-void

    :cond_ok
    new-instance v0, Ljava/lang/ref/WeakReference;
    invoke-direct {v0, p0}, Ljava/lang/ref/WeakReference;-><init>(Ljava/lang/Object;)V
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sCurrentActivity:Ljava/lang/ref/WeakReference;

    invoke-static {p0}, Lcom/sfp/privateclient/SFPPrivateClient;->ensurePrefsLoaded(Landroid/content/Context;)V

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->refreshHudPill()V

    # Refresh profile in background if logged in
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v0
    if-eqz v0, :cond_hb
    const/4 v0, 0x5
    const/4 v1, 0x0
    invoke-static {v0, v1, v1, v1, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V

    :cond_hb
    sget-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunning:Z
    if-nez v0, :cond_done
    const/4 v0, 0x1
    sput-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunning:Z
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunnable:Ljava/lang/Runnable;
    if-nez v0, :cond_post
    new-instance v0, Lcom/sfp/privateclient/SFPPrivateClient$1;
    invoke-direct {v0}, Lcom/sfp/privateclient/SFPPrivateClient$1;-><init>()V
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunnable:Ljava/lang/Runnable;

    :cond_post
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    const-wide/32 v2, 0xea60
    invoke-virtual {v1, v0, v2, v3}, Landroid/os/Handler;->postDelayed(Ljava/lang/Runnable;J)Z

    :cond_done
    return-void
.end method

.method public static onActivityPause(Landroid/app/Activity;)V
    .locals 2

    const/4 v0, 0x0
    sput-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunning:Z
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunnable:Ljava/lang/Runnable;
    if-eqz v0, :cond_done
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    invoke-virtual {v1, v0}, Landroid/os/Handler;->removeCallbacks(Ljava/lang/Runnable;)V

    :cond_done
    return-void
.end method

.method public static isLoggedIn()Z
    .locals 1

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    if-eqz v0, :cond_no
    invoke-virtual {v0}, Ljava/lang/String;->length()I
    move-result v0
    if-lez v0, :cond_no
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;
    if-eqz v0, :cond_no
    invoke-virtual {v0}, Ljava/lang/String;->length()I
    move-result v0
    if-lez v0, :cond_no
    const/4 v0, 0x1
    return v0

    :cond_no
    const/4 v0, 0x0
    return v0
.end method

.method public static getPlayerId()Ljava/lang/String;
    .locals 1

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;
    if-nez v0, :cond_ok
    const-string v0, ""

    :cond_ok
    return-object v0
.end method

.method public static getDisplayName()Ljava/lang/String;
    .locals 1

    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sDisplayName:Ljava/lang/String;
    if-eqz v0, :cond_try_user
    invoke-virtual {v0}, Ljava/lang/String;->length()I
    move-result v0
    if-lez v0, :cond_try_user
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sDisplayName:Ljava/lang/String;
    return-object v0

    :cond_try_user
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;
    if-eqz v0, :cond_empty
    return-object v0

    :cond_empty
    const-string v0, "Player"
    return-object v0
.end method

.method public static handleLogin(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;JZ)V
    .locals 7

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-eqz v0, :cond_chk
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->ensurePrefsLoaded(Landroid/content/Context;)V

    :cond_chk
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v1
    if-eqz v1, :cond_not_logged_in

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getPlayerId()Ljava/lang/String;
    move-result-object v2
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getDisplayName()Ljava/lang/String;
    move-result-object v3
    const/4 v4, 0x1
    move-object v1, p0
    move-wide v5, p1
    invoke-static/range {v1 .. v6}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->c(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;Ljava/lang/String;ZJ)V
    return-void

    :cond_not_logged_in
    if-eqz p3, :cond_interactive
    const-string v2, ""
    const-string v3, ""
    const/4 v4, 0x0
    move-object v1, p0
    move-wide v5, p1
    invoke-static/range {v1 .. v6}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->c(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;Ljava/lang/String;ZJ)V
    return-void

    :cond_interactive
    sput-object p0, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    sput-wide p1, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginCallback:J
    if-eqz v0, :cond_fail
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->showControlPanel(Landroid/app/Activity;)V
    return-void

    :cond_fail
    const-string v2, ""
    const-string v3, ""
    const/4 v4, 0x0
    move-object v1, p0
    move-wide v5, p1
    invoke-static/range {v1 .. v6}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->c(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;Ljava/lang/String;ZJ)V
    return-void
.end method

.method public static handleLoadFriends(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;J)V
    .locals 6

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v0
    if-nez v0, :cond_fetch
    const/4 v1, 0x0
    new-array v2, v1, [Ljava/lang/String;
    move-object v0, p0
    move-object v3, v2
    move-wide v4, p1
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->sfpInvokeLoadFriendVector(Z[Ljava/lang/String;[Ljava/lang/String;J)V
    return-void

    :cond_fetch
    new-instance v0, Lcom/sfp/privateclient/SFPPrivateClient$4;
    const/4 v1, 0x6
    invoke-direct {v0, v1, p0, p1, p2}, Lcom/sfp/privateclient/SFPPrivateClient$4;-><init>(ILcom/firemonkeys/cloudcellapi/GooglePlayWorker;J)V
    new-instance v1, Ljava/lang/Thread;
    invoke-direct {v1, v0}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v1}, Ljava/lang/Thread;->start()V
    return-void
.end method

.method public static handleLoadProfile(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;J)V
    .locals 3

    const/4 v0, 0x2
    new-array v0, v0, [Ljava/lang/String;
    if-nez p1, :cond_has_id
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getPlayerId()Ljava/lang/String;
    move-result-object p1

    :cond_has_id
    const/4 v1, 0x0
    aput-object p1, v0, v1
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getDisplayName()Ljava/lang/String;
    move-result-object v1
    const/4 v2, 0x1
    aput-object v1, v0, v2
    invoke-static {p0, v2, v0, p2, p3}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->b(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Z[Ljava/lang/String;J)V
    return-void
.end method

.method public static handleLogout(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;J)V
    .locals 1

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->clearSession()V
    invoke-virtual {p0, p1, p2}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->sfpInvokeLogout(J)V
    return-void
.end method

.method public static clearSession()V
    .locals 1

    const-string v0, ""
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;
    const/4 v0, 0x0
    sput v0, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    sput v0, Lcom/sfp/privateclient/SFPPrivateClient;->sFriendCount:I
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-eqz v0, :cond_hud
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->persistPrefs(Landroid/content/Context;)V

    :cond_hud
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->refreshHudPill()V
    return-void
.end method

.method public static notifyPendingLoginSuccess()V
    .locals 7

    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v1, :cond_done
    sget-wide v5, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginCallback:J
    const/4 v0, 0x0
    sput-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    const-wide/16 v2, 0x0
    sput-wide v2, Lcom/sfp/privateclient/SFPPrivateClient;->sPendingLoginCallback:J
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getPlayerId()Ljava/lang/String;
    move-result-object v2
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getDisplayName()Ljava/lang/String;
    move-result-object v3
    const/4 v4, 0x1
    invoke-static/range {v1 .. v6}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->c(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;Ljava/lang/String;ZJ)V

    :cond_done
    return-void
.end method

.method public static applyAccountJson(Lorg/json/JSONObject;)V
    .locals 3

    if-nez p0, :cond_ok
    return-void

    :cond_ok
    const-string v0, "account"
    invoke-virtual {p0, v0}, Lorg/json/JSONObject;->optJSONObject(Ljava/lang/String;)Lorg/json/JSONObject;
    move-result-object v0
    if-nez v0, :cond_use_acct
    move-object v0, p0

    :cond_use_acct
    const-string v1, "auth_token"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    if-eqz v1, :cond_gc
    invoke-virtual {v1}, Ljava/lang/String;->length()I
    move-result v2
    if-lez v2, :cond_gc
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;

    :cond_gc
    const-string v1, "gc_player_id"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    if-eqz v1, :cond_user
    invoke-virtual {v1}, Ljava/lang/String;->length()I
    move-result v2
    if-lez v2, :cond_user
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sGcPlayerId:Ljava/lang/String;

    :cond_user
    const-string v1, "username"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    if-eqz v1, :cond_disp
    invoke-virtual {v1}, Ljava/lang/String;->length()I
    move-result v2
    if-lez v2, :cond_disp
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;

    :cond_disp
    const-string v1, "display_name"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optString(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    if-eqz v1, :cond_pts
    invoke-virtual {v1}, Ljava/lang/String;->length()I
    move-result v2
    if-lez v2, :cond_pts
    sput-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sDisplayName:Ljava/lang/String;

    :cond_pts
    const-string v1, "playtime_points"
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z
    move-result v2
    if-eqz v2, :cond_top_pts
    invoke-virtual {v0, v1}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;)I
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    goto :cond_ppm

    :cond_top_pts
    invoke-virtual {p0, v1}, Lorg/json/JSONObject;->has(Ljava/lang/String;)Z
    move-result v2
    if-eqz v2, :cond_ppm
    invoke-virtual {p0, v1}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;)I
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I

    :cond_ppm
    const-string v1, "points_per_minute"
    invoke-virtual {p0, v1}, Lorg/json/JSONObject;->optInt(Ljava/lang/String;)I
    move-result v1
    if-lez v1, :cond_friends
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPpm:I

    :cond_friends
    const-string v1, "friends"
    invoke-virtual {p0, v1}, Lorg/json/JSONObject;->optJSONArray(Ljava/lang/String;)Lorg/json/JSONArray;
    move-result-object v1
    if-eqz v1, :cond_save
    invoke-virtual {v1}, Lorg/json/JSONArray;->length()I
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sFriendCount:I

    :cond_save
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v1
    if-eqz v1, :cond_done
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->persistPrefs(Landroid/content/Context;)V

    :cond_done
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->refreshHudPill()V
    return-void
.end method

.method public static startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V
    .locals 7

    new-instance v0, Lcom/sfp/privateclient/SFPPrivateClient$4;
    move v1, p0
    move-object v2, p1
    move-object v3, p2
    move-object v4, p3
    move-object v5, p4
    invoke-direct/range {v0 .. v5}, Lcom/sfp/privateclient/SFPPrivateClient$4;-><init>(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V
    new-instance v1, Ljava/lang/Thread;
    invoke-direct {v1, v0}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v1}, Ljava/lang/Thread;->start()V
    return-void
.end method

.method public static httpJson(Ljava/lang/String;Ljava/lang/String;Lorg/json/JSONObject;)Lorg/json/JSONObject;
    .locals 6

    const/4 v0, 0x0
    :try_start_0
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->normalizeServerUrl(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
    new-instance v2, Ljava/lang/StringBuilder;
    invoke-direct {v2}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v2, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2, p0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v2}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1

    new-instance v2, Ljava/net/URL;
    invoke-direct {v2, v1}, Ljava/net/URL;-><init>(Ljava/lang/String;)V
    invoke-virtual {v2}, Ljava/net/URL;->openConnection()Ljava/net/URLConnection;
    move-result-object v1
    check-cast v1, Ljava/net/HttpURLConnection;

    const/16 v2, 0x2710
    invoke-virtual {v1, v2}, Ljava/net/HttpURLConnection;->setConnectTimeout(I)V
    invoke-virtual {v1, v2}, Ljava/net/HttpURLConnection;->setReadTimeout(I)V
    invoke-virtual {v1, p1}, Ljava/net/HttpURLConnection;->setRequestMethod(Ljava/lang/String;)V
    const-string v2, "Accept"
    const-string v3, "application/json"
    invoke-virtual {v1, v2, v3}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V

    sget-object v2, Lcom/sfp/privateclient/SFPPrivateClient;->sAuthToken:Ljava/lang/String;
    if-eqz v2, :cond_no_tok
    invoke-virtual {v2}, Ljava/lang/String;->length()I
    move-result v4
    if-lez v4, :cond_no_tok
    new-instance v4, Ljava/lang/StringBuilder;
    const-string v5, "Bearer "
    invoke-direct {v4, v5}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    invoke-virtual {v4, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v2
    const-string v4, "Authorization"
    invoke-virtual {v1, v4, v2}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V

    :cond_no_tok
    if-eqz p2, :cond_read
    const/4 v2, 0x1
    invoke-virtual {v1, v2}, Ljava/net/HttpURLConnection;->setDoOutput(Z)V
    const-string v2, "Content-Type"
    invoke-virtual {v1, v2, v3}, Ljava/net/HttpURLConnection;->setRequestProperty(Ljava/lang/String;Ljava/lang/String;)V
    invoke-virtual {p2}, Lorg/json/JSONObject;->toString()Ljava/lang/String;
    move-result-object v2
    const-string v3, "UTF-8"
    invoke-virtual {v2, v3}, Ljava/lang/String;->getBytes(Ljava/lang/String;)[B
    move-result-object v2
    invoke-virtual {v1}, Ljava/net/HttpURLConnection;->getOutputStream()Ljava/io/OutputStream;
    move-result-object v3
    invoke-virtual {v3, v2}, Ljava/io/OutputStream;->write([B)V
    invoke-virtual {v3}, Ljava/io/OutputStream;->close()V

    :cond_read
    invoke-virtual {v1}, Ljava/net/HttpURLConnection;->getResponseCode()I
    move-result v2
    const/16 v3, 0x190
    if-lt v2, v3, :cond_ok_stream
    invoke-virtual {v1}, Ljava/net/HttpURLConnection;->getErrorStream()Ljava/io/InputStream;
    move-result-object v2
    goto :goto_got_stream

    :cond_ok_stream
    invoke-virtual {v1}, Ljava/net/HttpURLConnection;->getInputStream()Ljava/io/InputStream;
    move-result-object v2

    :goto_got_stream
    if-nez v2, :cond_buf
    return-object v0

    :cond_buf
    new-instance v3, Ljava/io/BufferedReader;
    new-instance v4, Ljava/io/InputStreamReader;
    const-string v5, "UTF-8"
    invoke-direct {v4, v2, v5}, Ljava/io/InputStreamReader;-><init>(Ljava/io/InputStream;Ljava/lang/String;)V
    invoke-direct {v3, v4}, Ljava/io/BufferedReader;-><init>(Ljava/io/Reader;)V
    new-instance v4, Ljava/lang/StringBuilder;
    invoke-direct {v4}, Ljava/lang/StringBuilder;-><init>()V

    :goto_line
    invoke-virtual {v3}, Ljava/io/BufferedReader;->readLine()Ljava/lang/String;
    move-result-object v5
    if-eqz v5, :cond_eof
    invoke-virtual {v4, v5}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    goto :goto_line

    :cond_eof
    invoke-virtual {v3}, Ljava/io/BufferedReader;->close()V
    invoke-virtual {v1}, Ljava/net/HttpURLConnection;->disconnect()V
    invoke-virtual {v4}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1
    new-instance v2, Lorg/json/JSONObject;
    invoke-direct {v2, v1}, Lorg/json/JSONObject;-><init>(Ljava/lang/String;)V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_err

    return-object v2

    :catch_err
    return-object v0
.end method

.method private static makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    .locals 2

    new-instance v0, Landroid/widget/Button;
    invoke-direct {v0, p0}, Landroid/widget/Button;-><init>(Landroid/content/Context;)V
    invoke-virtual {v0, p1}, Landroid/widget/Button;->setText(Ljava/lang/CharSequence;)V
    invoke-virtual {v0, p2}, Landroid/widget/Button;->setBackgroundColor(I)V
    const/4 v1, -0x1
    invoke-virtual {v0, v1}, Landroid/widget/Button;->setTextColor(I)V
    return-object v0
.end method

.method public static showControlPanel(Landroid/app/Activity;)V
    .locals 15

    if-nez p0, :cond_ok
    return-void

    :cond_ok
    invoke-static {p0}, Lcom/sfp/privateclient/SFPPrivateClient;->ensurePrefsLoaded(Landroid/content/Context;)V

    new-instance v0, Landroid/widget/ScrollView;
    invoke-direct {v0, p0}, Landroid/widget/ScrollView;-><init>(Landroid/content/Context;)V

    new-instance v1, Landroid/widget/LinearLayout;
    invoke-direct {v1, p0}, Landroid/widget/LinearLayout;-><init>(Landroid/content/Context;)V
    const/4 v2, 0x1
    invoke-virtual {v1, v2}, Landroid/widget/LinearLayout;->setOrientation(I)V
    const/16 v3, 0x1c
    invoke-virtual {v1, v3, v3, v3, v3}, Landroid/widget/LinearLayout;->setPadding(IIII)V
    const v3, -0xefe9de
    invoke-virtual {v1, v3}, Landroid/widget/LinearLayout;->setBackgroundColor(I)V

    # Status header (v9)
    new-instance v9, Landroid/widget/TextView;
    invoke-direct {v9, p0}, Landroid/widget/TextView;-><init>(Landroid/content/Context;)V
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->buildSummaryText()Ljava/lang/String;
    move-result-object v3
    invoke-virtual {v9, v3}, Landroid/widget/TextView;->setText(Ljava/lang/CharSequence;)V
    const v3, -0x1f0a01
    invoke-virtual {v9, v3}, Landroid/widget/TextView;->setTextColor(I)V
    const/high16 v3, 0x41600000    # 14.0f
    invoke-virtual {v9, v3}, Landroid/widget/TextView;->setTextSize(F)V
    const/4 v3, 0x0
    const/16 v10, 0x10
    invoke-virtual {v9, v3, v3, v3, v10}, Landroid/widget/TextView;->setPadding(IIII)V
    invoke-virtual {v1, v9}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # 1. Server URL Input (v4) + Save button
    new-instance v4, Landroid/widget/EditText;
    invoke-direct {v4, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    sget-object v3, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-virtual {v4, v3}, Landroid/widget/EditText;->setText(Ljava/lang/CharSequence;)V
    const-string v3, "Server URL (e.g. http://192.168.1.50)"
    invoke-virtual {v4, v3}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v3, -0x1
    invoke-virtual {v4, v3}, Landroid/widget/EditText;->setTextColor(I)V
    const v3, -0x665544
    invoke-virtual {v4, v3}, Landroid/widget/EditText;->setHintTextColor(I)V
    invoke-virtual {v4, v2}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v1, v4}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Save Server IP"
    const v10, -0xfd7b3a
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/4 v12, 0x0
    const/4 v13, 0x0
    invoke-direct {v11, v12, v4, v13, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # 2. Username (v5) + Password (v6) + Sign In / Register
    new-instance v5, Landroid/widget/EditText;
    invoke-direct {v5, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    sget-object v3, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;
    invoke-virtual {v5, v3}, Landroid/widget/EditText;->setText(Ljava/lang/CharSequence;)V
    const-string v3, "Username"
    invoke-virtual {v5, v3}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v3, -0x1
    invoke-virtual {v5, v3}, Landroid/widget/EditText;->setTextColor(I)V
    const v3, -0x665544
    invoke-virtual {v5, v3}, Landroid/widget/EditText;->setHintTextColor(I)V
    invoke-virtual {v5, v2}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v1, v5}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    new-instance v6, Landroid/widget/EditText;
    invoke-direct {v6, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v3, "Password"
    invoke-virtual {v6, v3}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v3, -0x1
    invoke-virtual {v6, v3}, Landroid/widget/EditText;->setTextColor(I)V
    const v3, -0x665544
    invoke-virtual {v6, v3}, Landroid/widget/EditText;->setHintTextColor(I)V
    invoke-virtual {v6, v2}, Landroid/widget/EditText;->setSingleLine(Z)V
    const/16 v3, 0x81
    invoke-virtual {v6, v3}, Landroid/widget/EditText;->setInputType(I)V
    invoke-virtual {v1, v6}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Sign In"
    const v10, -0xd95f18
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/4 v12, 0x1
    invoke-direct {v11, v12, v5, v6, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Register Account"
    const v10, -0xe94682
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/4 v12, 0x2
    invoke-direct {v11, v12, v5, v6, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # 3. Redeem Playtime Key (v7)
    new-instance v7, Landroid/widget/EditText;
    invoke-direct {v7, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v3, "Playtime Reward Key (SFP-...)"
    invoke-virtual {v7, v3}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v3, -0x1
    invoke-virtual {v7, v3}, Landroid/widget/EditText;->setTextColor(I)V
    const v3, -0x665544
    invoke-virtual {v7, v3}, Landroid/widget/EditText;->setHintTextColor(I)V
    invoke-virtual {v7, v2}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v1, v7}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Redeem Playtime Key"
    const v10, -0x387c00
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/4 v12, 0x3
    invoke-direct {v11, v12, v7, v13, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    # 4. Party Boat Friend (v8) + Sign Out
    new-instance v8, Landroid/widget/EditText;
    invoke-direct {v8, p0}, Landroid/widget/EditText;-><init>(Landroid/content/Context;)V
    const-string v3, "Party Boat Friend Username"
    invoke-virtual {v8, v3}, Landroid/widget/EditText;->setHint(Ljava/lang/CharSequence;)V
    const/4 v3, -0x1
    invoke-virtual {v8, v3}, Landroid/widget/EditText;->setTextColor(I)V
    const v3, -0x665544
    invoke-virtual {v8, v3}, Landroid/widget/EditText;->setHintTextColor(I)V
    invoke-virtual {v8, v2}, Landroid/widget/EditText;->setSingleLine(Z)V
    invoke-virtual {v1, v8}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Add Party Boat Friend"
    const v10, -0x9e7d34
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/4 v12, 0x7
    invoke-direct {v11, v12, v8, v13, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    const-string v3, "Sign Out"
    const v10, -0x80c0c0
    invoke-static {p0, v3, v10}, Lcom/sfp/privateclient/SFPPrivateClient;->makeButton(Landroid/content/Context;Ljava/lang/String;I)Landroid/widget/Button;
    move-result-object v10
    new-instance v11, Lcom/sfp/privateclient/SFPPrivateClient$6;
    const/16 v12, 0x8
    invoke-direct {v11, v12, v13, v13, v9}, Lcom/sfp/privateclient/SFPPrivateClient$6;-><init>(ILandroid/widget/EditText;Landroid/widget/EditText;Landroid/widget/TextView;)V
    invoke-virtual {v10, v11}, Landroid/widget/Button;->setOnClickListener(Landroid/view/View$OnClickListener;)V
    invoke-virtual {v1, v10}, Landroid/widget/LinearLayout;->addView(Landroid/view/View;)V

    invoke-virtual {v0, v1}, Landroid/widget/ScrollView;->addView(Landroid/view/View;)V

    new-instance v14, Landroid/app/AlertDialog$Builder;
    invoke-direct {v14, p0}, Landroid/app/AlertDialog$Builder;-><init>(Landroid/content/Context;)V
    const-string v3, "SFP Private Server (v119)"
    invoke-virtual {v14, v3}, Landroid/app/AlertDialog$Builder;->setTitle(Ljava/lang/CharSequence;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v14, v0}, Landroid/app/AlertDialog$Builder;->setView(Landroid/view/View;)Landroid/app/AlertDialog$Builder;
    const-string v3, "Close"
    invoke-virtual {v14, v3, v13}, Landroid/app/AlertDialog$Builder;->setNegativeButton(Ljava/lang/CharSequence;Landroid/content/DialogInterface$OnClickListener;)Landroid/app/AlertDialog$Builder;
    invoke-virtual {v14}, Landroid/app/AlertDialog$Builder;->show()Landroid/app/AlertDialog;

    return-void
.end method

.method public static buildSummaryText()Ljava/lang/String;
    .locals 2

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v0
    if-eqz v0, :cond_signed_out

    new-instance v0, Ljava/lang/StringBuilder;
    const-string v1, "Signed in: @"
    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sUsername:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v1, " | "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPoints:I
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, " PT (+"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget v1, Lcom/sfp/privateclient/SFPPrivateClient;->sPpm:I
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    const-string v1, "/min) | Friends: "
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget v1, Lcom/sfp/privateclient/SFPPrivateClient;->sFriendCount:I
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    return-object v0

    :cond_signed_out
    new-instance v0, Ljava/lang/StringBuilder;
    const-string v1, "Not signed in | Server: "
    invoke-direct {v0, v1}, Ljava/lang/StringBuilder;-><init>(Ljava/lang/String;)V
    sget-object v1, Lcom/sfp/privateclient/SFPPrivateClient;->sServerUrl:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0
    return-object v0
.end method
