.class Lcom/sfp/privateclient/SFPPrivateClient$7;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field final mMode:I
.field final mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
.field final mAcctMgr:Lcom/firemonkeys/cloudcellapi/AndroidAccountManager;
.field final mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
.field final mA:Ljava/lang/String;
.field final mB:Ljava/lang/String;
.field final mSuccess:Z
.field final mCb:J
.field final mUser:J

.method constructor <init>(ILcom/firemonkeys/cloudcellapi/GooglePlayWorker;Lcom/firemonkeys/cloudcellapi/AndroidAccountManager;Lcom/firemonkeys/cloudcellapi/FacebookWorker;Ljava/lang/String;Ljava/lang/String;ZJJ)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mMode:I
    iput-object p2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    iput-object p3, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mAcctMgr:Lcom/firemonkeys/cloudcellapi/AndroidAccountManager;
    iput-object p4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
    iput-object p5, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mA:Ljava/lang/String;
    iput-object p6, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mB:Ljava/lang/String;
    iput-boolean p7, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iput-wide p8, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iput-wide p10, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    return-void
.end method

.method public run()V
    .locals 14

    iget v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mMode:I

    # Mode 0: GooglePlayWorker async NativeLoginCallback
    if-nez v0, :cond_chk1
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v1, :cond_done
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mA:Ljava/lang/String;
    iget-object v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mB:Ljava/lang/String;
    iget-boolean v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-wide v5, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    const-wide/16 v7, 0x0
    cmp-long v0, v5, v7
    if-nez v0, :cond_gp_invoke
    const/4 v0, 0x1
    sput-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sSessionChanged:Z
    return-void

    :cond_gp_invoke
    invoke-static/range {v1 .. v6}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->c(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Ljava/lang/String;Ljava/lang/String;ZJ)V
    return-void

    # Mode 1: AndroidAccountManager async LoginCompleteCallback
    :cond_chk1
    const/4 v1, 0x1
    if-ne v0, v1, :cond_chk9
    iget-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mAcctMgr:Lcom/firemonkeys/cloudcellapi/AndroidAccountManager;
    if-eqz v0, :cond_done
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-wide v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/AndroidAccountManager;->sfpInvokeLoginComplete(ZJJ)V
    return-void

    # Mode 9: GooglePlayWorker async LogoutCallback
    :cond_chk9
    const/16 v1, 0x9
    if-ne v0, v1, :cond_chk10
    iget-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v0, :cond_done
    iget-wide v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    invoke-virtual {v0, v1, v2}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->sfpInvokeLogout(J)V
    return-void

    # Mode 10: GooglePlayWorker async empty/fail LoadFriendVectorCallback
    :cond_chk10
    const/16 v1, 0xa
    if-ne v0, v1, :cond_chk11
    iget-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v0, :cond_done
    const/4 v1, 0x0
    new-array v2, v1, [Ljava/lang/String;
    move-object v3, v2
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->sfpInvokeLoadFriendVector(Z[Ljava/lang/String;[Ljava/lang/String;J)V
    return-void

    # Mode 11: GooglePlayWorker async LoadProfileCallback
    :cond_chk11
    const/16 v1, 0xb
    if-ne v0, v1, :cond_chk2
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mGpWorker:Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;
    if-eqz v1, :cond_done
    const/4 v0, 0x2
    new-array v3, v0, [Ljava/lang/String;
    const/4 v0, 0x0
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mA:Ljava/lang/String;
    aput-object v2, v3, v0
    const/4 v2, 0x1
    iget-object v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mB:Ljava/lang/String;
    aput-object v4, v3, v2
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    invoke-static {v1, v2, v3, v4, v5}, Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;->b(Lcom/firemonkeys/cloudcellapi/GooglePlayWorker;Z[Ljava/lang/String;J)V
    return-void

    # Mode 2: FacebookWorker async LoginCallback
    :cond_chk2
    iget-object v10, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mFbWorker:Lcom/firemonkeys/cloudcellapi/FacebookWorker;
    if-nez v10, :cond_fb_dispatch
    return-void

    :cond_fb_dispatch
    const/4 v1, 0x2
    if-ne v0, v1, :cond_chk3
    move-object v0, v10
    iget-object v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mA:Ljava/lang/String;
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mB:Ljava/lang/String;
    move-object v3, v2
    const-string v4, ""
    move-object v5, v4
    iget-wide v6, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v8, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v9}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeLogin(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;JJ)V
    return-void

    # Mode 3: FacebookWorker async RefreshLoginCallback
    :cond_chk3
    const/4 v1, 0x3
    if-ne v0, v1, :cond_chk4
    move-object v0, v10
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-wide v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeRefreshLogin(ZJJ)V
    return-void

    # Mode 4: FacebookWorker async LogoutCallback
    :cond_chk4
    const/4 v1, 0x4
    if-ne v0, v1, :cond_chk5
    move-object v0, v10
    iget-wide v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual {v0, v1, v2, v3, v4}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeLogout(JJ)V
    return-void

    # Mode 5: FacebookWorker async empty/fail LoadFriendVectorCallback
    :cond_chk5
    const/4 v1, 0x5
    if-ne v0, v1, :cond_chk6
    const/4 v1, 0x0
    new-array v2, v1, [Ljava/lang/String;
    move-object v0, v10
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    move-object v3, v2
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v6, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v7}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeLoadFriendVector(Z[Ljava/lang/String;[Ljava/lang/String;JJ)V
    return-void

    # Mode 6: FacebookWorker async PermissionCheckCallback
    :cond_chk6
    const/4 v1, 0x6
    if-ne v0, v1, :cond_chk7
    move-object v0, v10
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-wide v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokePermissionCheck(ZJJ)V
    return-void

    # Mode 7: FacebookWorker async PermissionGrantCallback
    :cond_chk7
    const/4 v1, 0x7
    if-ne v0, v1, :cond_chk8
    move-object v0, v10
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-wide v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v4, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v5}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokePermissionGrant(ZJJ)V
    return-void

    # Mode 8: FacebookWorker async LoadAvatarUrlCallback
    :cond_chk8
    const/16 v1, 0x8
    if-ne v0, v1, :cond_done
    move-object v0, v10
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mSuccess:Z
    iget-object v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mA:Ljava/lang/String;
    iget-wide v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mCb:J
    iget-wide v5, p0, Lcom/sfp/privateclient/SFPPrivateClient$7;->mUser:J
    invoke-virtual/range {v0 .. v6}, Lcom/firemonkeys/cloudcellapi/FacebookWorker;->sfpInvokeLoadAvatarUrl(ZLjava/lang/String;JJ)V

    :cond_done
    return-void
.end method
