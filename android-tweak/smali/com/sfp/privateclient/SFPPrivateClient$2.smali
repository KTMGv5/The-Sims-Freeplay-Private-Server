.class Lcom/sfp/privateclient/SFPPrivateClient$2;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnTouchListener;

.field private mDownRawX:F
.field private mDownRawY:F
.field private mStartX:F
.field private mStartY:F
.field private mDragging:Z

.method constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public onTouch(Landroid/view/View;Landroid/view/MotionEvent;)Z
    .locals 6

    invoke-virtual {p2}, Landroid/view/MotionEvent;->getActionMasked()I
    move-result v0

    # ACTION_DOWN = 0
    if-nez v0, :cond_chk_move
    invoke-virtual {p2}, Landroid/view/MotionEvent;->getRawX()F
    move-result v1
    iput v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDownRawX:F
    invoke-virtual {p2}, Landroid/view/MotionEvent;->getRawY()F
    move-result v1
    iput v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDownRawY:F
    invoke-virtual {p1}, Landroid/view/View;->getX()F
    move-result v1
    iput v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mStartX:F
    invoke-virtual {p1}, Landroid/view/View;->getY()F
    move-result v1
    iput v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mStartY:F
    const/4 v1, 0x0
    iput-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDragging:Z
    const/4 v1, 0x1
    return v1

    :cond_chk_move
    # ACTION_MOVE = 2
    const/4 v1, 0x2
    if-ne v0, v1, :cond_chk_up
    invoke-virtual {p2}, Landroid/view/MotionEvent;->getRawX()F
    move-result v1
    iget v2, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDownRawX:F
    sub-float/2addr v1, v2

    invoke-virtual {p2}, Landroid/view/MotionEvent;->getRawY()F
    move-result v2
    iget v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDownRawY:F
    sub-float/2addr v2, v3

    iget-boolean v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDragging:Z
    if-nez v3, :cond_move_apply

    invoke-virtual {p1}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v3
    const/16 v4, 0x8
    invoke-static {v3, v4}, Lcom/sfp/privateclient/SFPPrivateClient;->dp(Landroid/content/Context;I)I
    move-result v3
    int-to-float v3, v3

    invoke-static {v1}, Ljava/lang/Math;->abs(F)F
    move-result v4
    cmpl-float v4, v4, v3
    if-gtz v4, :cond_start_drag
    invoke-static {v2}, Ljava/lang/Math;->abs(F)F
    move-result v4
    cmpl-float v3, v4, v3
    if-lez v3, :cond_ret_true

    :cond_start_drag
    const/4 v3, 0x1
    iput-boolean v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDragging:Z

    :cond_move_apply
    iget v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mStartX:F
    add-float/2addr v1, v3
    iget v3, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mStartY:F
    add-float/2addr v2, v3

    invoke-virtual {p1}, Landroid/view/View;->getParent()Landroid/view/ViewParent;
    move-result-object v3
    instance-of v4, v3, Landroid/view/View;
    if-eqz v4, :cond_set_xy

    check-cast v3, Landroid/view/View;
    invoke-virtual {v3}, Landroid/view/View;->getWidth()I
    move-result v4
    invoke-virtual {p1}, Landroid/view/View;->getWidth()I
    move-result v5
    sub-int/2addr v4, v5
    int-to-float v4, v4
    const/4 v5, 0x0
    cmpl-float v5, v4, v5
    if-lez v5, :cond_clamp_y
    const/4 v5, 0x0
    cmpg-float v5, v1, v5
    if-gez v5, :cond_chk_max_x
    const/4 v1, 0x0
    goto :cond_clamp_y

    :cond_chk_max_x
    cmpl-float v5, v1, v4
    if-lez v5, :cond_clamp_y
    move v1, v4

    :cond_clamp_y
    invoke-virtual {v3}, Landroid/view/View;->getHeight()I
    move-result v4
    invoke-virtual {p1}, Landroid/view/View;->getHeight()I
    move-result v5
    sub-int/2addr v4, v5
    int-to-float v4, v4
    const/4 v5, 0x0
    cmpl-float v5, v4, v5
    if-lez v5, :cond_set_xy
    const/4 v5, 0x0
    cmpg-float v5, v2, v5
    if-gez v5, :cond_chk_max_y
    const/4 v2, 0x0
    goto :goto_set_xy

    :cond_chk_max_y
    cmpl-float v5, v2, v4
    if-lez v5, :cond_set_xy
    move v2, v4

    :cond_set_xy
    :goto_set_xy
    invoke-virtual {p1, v1}, Landroid/view/View;->setX(F)V
    invoke-virtual {p1, v2}, Landroid/view/View;->setY(F)V

    :cond_ret_true
    const/4 v0, 0x1
    return v0

    :cond_chk_up
    const/4 v1, 0x1
    if-eq v0, v1, :cond_up_or_cancel
    const/4 v1, 0x3
    if-ne v0, v1, :cond_ret_false

    :cond_up_or_cancel
    iget-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDragging:Z
    if-eqz v1, :cond_was_tap

    const/4 v1, 0x0
    iput-boolean v1, p0, Lcom/sfp/privateclient/SFPPrivateClient$2;->mDragging:Z
    invoke-virtual {p1}, Landroid/view/View;->getX()F
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudX:F
    invoke-virtual {p1}, Landroid/view/View;->getY()F
    move-result v1
    sput v1, Lcom/sfp/privateclient/SFPPrivateClient;->sHudY:F
    invoke-virtual {p1}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v1
    invoke-static {v1}, Lcom/sfp/privateclient/SFPPrivateClient;->persistPrefs(Landroid/content/Context;)V
    const/4 v0, 0x1
    return v0

    :cond_was_tap
    const/4 v1, 0x1
    if-ne v0, v1, :cond_ret_ok
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-eqz v0, :cond_ret_ok
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->showControlPanel(Landroid/app/Activity;)V

    :cond_ret_ok
    const/4 v0, 0x1
    return v0

    :cond_ret_false
    const/4 v0, 0x0
    return v0
.end method
