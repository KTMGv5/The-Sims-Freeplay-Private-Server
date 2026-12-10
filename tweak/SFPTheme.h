/*
 * SFPTheme.h — Shared "Plumbob Material You Dark" (Material 3) Design System Tokens
 * & UIKit Helpers (iOS 8.0+ / armv7 / MRC -fno-objc-arc).
 *
 * IMPORTANT: Header-only (`#define`, `typedef enum`, `static inline`).
 * Contains NO @interface or @implementation declarations so `SFPPrivateCore.dylib`
 * and `SFPPrivateAddons.dylib` share identical tokens with zero ObjC runtime
 * duplicate-class collisions and zero dyld link coupling.
 */

#ifndef SFP_THEME_H
#define SFP_THEME_H

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <stdint.h>

// ============================================================================
// Material 3 Tonal Dark Palette Tokens (parseable by tools/audit_tweak_ui.py)
// ============================================================================
#define SFP_M3_SURFACE_HEX             0x111419UL
#define SFP_M3_CONTAINER_HEX           0x181D25UL
#define SFP_M3_CONTAINER_HIGH_HEX      0x212833UL
#define SFP_M3_CONTAINER_HIGHEST_HEX   0x2B3442UL
#define SFP_M3_CONSOLE_HEX             0x0C0F14UL
#define SFP_M3_SNACKBAR_HEX            0x1E2430UL
#define SFP_M3_PILL_TOP_HEX            0x151A24UL
#define SFP_M3_PILL_BOT_HEX            0x1F2735UL

#define SFP_M3_PRIMARY_HEX             0x34D399UL
#define SFP_M3_ON_PRIMARY_HEX          0x052E1EUL
#define SFP_M3_PRIMARY_TONAL_HEX       0x133529UL
#define SFP_M3_ON_PRIMARY_TONAL_HEX    0x7EE8B8UL

#define SFP_M3_SECONDARY_TONAL_HEX     0x132B3DUL
#define SFP_M3_ON_SECONDARY_TONAL_HEX  0x8CD4FAUL

#define SFP_M3_TERTIARY_TONAL_HEX      0x332711UL
#define SFP_M3_ON_TERTIARY_TONAL_HEX   0xFDE08DUL

#define SFP_M3_VIOLET_TONAL_HEX        0x281D3DUL
#define SFP_M3_ON_VIOLET_TONAL_HEX     0xD4BBFFUL

#define SFP_M3_TEAL_TONAL_HEX          0x123438UL
#define SFP_M3_ON_TEAL_TONAL_HEX       0x6EE7E7UL

#define SFP_M3_ERROR_TONAL_HEX         0x3B1A1FUL
#define SFP_M3_ON_ERROR_TONAL_HEX      0xFCA5A5UL

#define SFP_M3_ON_SURFACE_HEX          0xF1F5F9UL
#define SFP_M3_ON_SURFACE_VAR_HEX      0x9BA7B8UL
#define SFP_M3_ON_SURFACE_MUTED_HEX    0x8C9BB0UL
#define SFP_M3_OUTLINE_HEX             0x334155UL

// Concentric Corner Radius Scale
#define SFP_M3_RADIUS_SHEET            24.0f
#define SFP_M3_RADIUS_CARD             16.0f
#define SFP_M3_RADIUS_TILE             14.0f
#define SFP_M3_RADIUS_INPUT            12.0f

// ============================================================================
// Button & Card Tonal Roles
// ============================================================================
typedef enum {
    SFPMaterialRolePrimarySolid = 0,
    SFPMaterialRolePrimaryTonal,
    SFPMaterialRoleSecondaryTonal,
    SFPMaterialRoleTertiaryTonal,
    SFPMaterialRoleVioletTonal,
    SFPMaterialRoleTealTonal,
    SFPMaterialRoleNeutralTonal,
    SFPMaterialRoleDestructiveTonal,
    SFPMaterialRoleTextGhost
} SFPMaterialRole;

// ============================================================================
// Inline Color & Drawing Helpers (MRC Safe)
// ============================================================================
static inline UIColor *SFPColorFromHex(uint32_t hex, CGFloat alpha) {
    CGFloat r = (CGFloat)((hex >> 16) & 0xFFU) / 255.0f;
    CGFloat g = (CGFloat)((hex >> 8) & 0xFFU) / 255.0f;
    CGFloat b = (CGFloat)(hex & 0xFFU) / 255.0f;
    return [UIColor colorWithRed:r green:g blue:b alpha:alpha];
}

static inline UIColor *SFPBlendColorTowardWhite(uint32_t hex, CGFloat amount, CGFloat alpha) {
    CGFloat r = (CGFloat)((hex >> 16) & 0xFFU) / 255.0f;
    CGFloat g = (CGFloat)((hex >> 8) & 0xFFU) / 255.0f;
    CGFloat b = (CGFloat)(hex & 0xFFU) / 255.0f;
    r = r + (1.0f - r) * amount;
    g = g + (1.0f - g) * amount;
    b = b + (1.0f - b) * amount;
    return [UIColor colorWithRed:r green:g blue:b alpha:alpha];
}

static inline UIImage *SFPMaterialImageWithColor(UIColor *color) {
    CGRect rect = CGRectMake(0.0f, 0.0f, 1.0f, 1.0f);
    UIGraphicsBeginImageContextWithOptions(rect.size, NO, 0.0f);
    CGContextRef ctx = UIGraphicsGetCurrentContext();
    if (ctx && color) {
        CGContextSetFillColorWithColor(ctx, color.CGColor);
        CGContextFillRect(ctx, rect);
    }
    UIImage *img = UIGraphicsGetImageFromCurrentImageContext();
    UIGraphicsEndImageContext();
    return img;
}

static inline void SFPMaterialStyleButton(UIButton *b, SFPMaterialRole role, CGFloat cornerRadius) {
    if (!b) return;
    uint32_t bgHex = SFP_M3_CONTAINER_HIGH_HEX;
    uint32_t fgHex = SFP_M3_ON_SURFACE_HEX;
    uint32_t bdHex = SFP_M3_OUTLINE_HEX;
    CGFloat bgAlpha = 1.0f;
    CGFloat bdAlpha = 0.28f;
    CGFloat pressLift = 0.12f;

    switch (role) {
        case SFPMaterialRolePrimarySolid:
            bgHex = SFP_M3_PRIMARY_HEX;
            fgHex = SFP_M3_ON_PRIMARY_HEX;
            bdHex = SFP_M3_PRIMARY_HEX;
            bdAlpha = 0.0f;
            pressLift = 0.18f;
            break;
        case SFPMaterialRolePrimaryTonal:
            bgHex = SFP_M3_PRIMARY_TONAL_HEX;
            fgHex = SFP_M3_ON_PRIMARY_TONAL_HEX;
            bdHex = SFP_M3_PRIMARY_HEX;
            bdAlpha = 0.26f;
            break;
        case SFPMaterialRoleSecondaryTonal:
            bgHex = SFP_M3_SECONDARY_TONAL_HEX;
            fgHex = SFP_M3_ON_SECONDARY_TONAL_HEX;
            bdHex = SFP_M3_ON_SECONDARY_TONAL_HEX;
            bdAlpha = 0.22f;
            break;
        case SFPMaterialRoleTertiaryTonal:
            bgHex = SFP_M3_TERTIARY_TONAL_HEX;
            fgHex = SFP_M3_ON_TERTIARY_TONAL_HEX;
            bdHex = SFP_M3_ON_TERTIARY_TONAL_HEX;
            bdAlpha = 0.22f;
            break;
        case SFPMaterialRoleVioletTonal:
            bgHex = SFP_M3_VIOLET_TONAL_HEX;
            fgHex = SFP_M3_ON_VIOLET_TONAL_HEX;
            bdHex = SFP_M3_ON_VIOLET_TONAL_HEX;
            bdAlpha = 0.22f;
            break;
        case SFPMaterialRoleTealTonal:
            bgHex = SFP_M3_TEAL_TONAL_HEX;
            fgHex = SFP_M3_ON_TEAL_TONAL_HEX;
            bdHex = SFP_M3_ON_TEAL_TONAL_HEX;
            bdAlpha = 0.24f;
            break;
        case SFPMaterialRoleDestructiveTonal:
            bgHex = SFP_M3_ERROR_TONAL_HEX;
            fgHex = SFP_M3_ON_ERROR_TONAL_HEX;
            bdHex = SFP_M3_ON_ERROR_TONAL_HEX;
            bdAlpha = 0.24f;
            break;
        case SFPMaterialRoleTextGhost:
            bgHex = SFP_M3_CONTAINER_HIGH_HEX;
            fgHex = SFP_M3_ON_SURFACE_VAR_HEX;
            bdHex = SFP_M3_OUTLINE_HEX;
            bgAlpha = 0.0f;
            bdAlpha = 0.0f;
            break;
        case SFPMaterialRoleNeutralTonal:
        default:
            bgHex = SFP_M3_CONTAINER_HIGH_HEX;
            fgHex = SFP_M3_ON_SURFACE_HEX;
            bdHex = SFP_M3_OUTLINE_HEX;
            bdAlpha = 0.34f;
            break;
    }

    UIColor *normalBg = SFPColorFromHex(bgHex, bgAlpha);
    UIColor *highBg = (role == SFPMaterialRoleTextGhost)
        ? SFPColorFromHex(SFP_M3_CONTAINER_HIGH_HEX, 0.55f)
        : SFPBlendColorTowardWhite(bgHex, pressLift, 1.0f);

    b.backgroundColor = [UIColor clearColor];
    b.clipsToBounds = YES;
    b.layer.cornerRadius = cornerRadius;
    b.layer.borderWidth = (bdAlpha > 0.01f) ? 1.0f : 0.0f;
    b.layer.borderColor = SFPColorFromHex(bdHex, bdAlpha).CGColor;
    [b setBackgroundImage:SFPMaterialImageWithColor(normalBg) forState:UIControlStateNormal];
    [b setBackgroundImage:SFPMaterialImageWithColor(highBg) forState:UIControlStateHighlighted];
    [b setTitleColor:SFPColorFromHex(fgHex, 1.0f) forState:UIControlStateNormal];
    [b setTitleColor:SFPColorFromHex(fgHex, 0.72f) forState:UIControlStateHighlighted];
}

static inline UIButton *SFPMaterialMakeButton(NSString *title,
                                              CGRect frame,
                                              SFPMaterialRole role,
                                              CGFloat cornerRadius,
                                              id target,
                                              SEL action,
                                              NSInteger tag) {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
    b.frame = frame;
    b.tag = tag;
    [b setTitle:title forState:UIControlStateNormal];
    b.titleLabel.font = [UIFont boldSystemFontOfSize:13.0f];
    b.titleLabel.adjustsFontSizeToFitWidth = YES;
    b.titleLabel.minimumScaleFactor = 0.78f;
    SFPMaterialStyleButton(b, role, cornerRadius);
    if (target && action) {
        [b addTarget:target action:action forControlEvents:UIControlEventTouchUpInside];
    }
    return b;
}

static inline UIView *SFPMaterialMakeCard(CGRect frame, uint32_t bgHex, CGFloat radius, CGFloat borderAlpha) {
    UIView *card = [[UIView alloc] initWithFrame:frame];
    card.backgroundColor = SFPColorFromHex(bgHex, 1.0f);
    card.layer.cornerRadius = radius;
    card.layer.borderWidth = (borderAlpha > 0.01f) ? 1.0f : 0.0f;
    card.layer.borderColor = [UIColor colorWithWhite:1.0f alpha:borderAlpha].CGColor;
    card.clipsToBounds = YES;
    return [card autorelease];
}

static inline void SFPMaterialApplyShadow(UIView *v, CGFloat radius, float opacity) {
    if (!v) return;
    v.layer.shadowColor = [UIColor blackColor].CGColor;
    v.layer.shadowOffset = CGSizeMake(0.0f, 10.0f);
    v.layer.shadowRadius = radius;
    v.layer.shadowOpacity = opacity;
}

static inline UIVisualEffectView *SFPMaterialAddFrostedBackdrop(UIView *rootView, id dismissTarget, SEL dismissSel) {
    if (!rootView) return nil;
    UIBlurEffect *blur = [UIBlurEffect effectWithStyle:UIBlurEffectStyleDark];
    UIVisualEffectView *ve = [[UIVisualEffectView alloc] initWithEffect:blur];
    ve.frame = rootView.bounds;
    ve.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;

    UIView *scrim = [[UIView alloc] initWithFrame:ve.bounds];
    scrim.backgroundColor = SFPColorFromHex(SFP_M3_CONSOLE_HEX, 0.36f);
    scrim.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [ve.contentView addSubview:scrim];
    [scrim release];

    if (dismissTarget && dismissSel) {
        UIButton *dismissBtn = [UIButton buttonWithType:UIButtonTypeCustom];
        dismissBtn.frame = ve.bounds;
        dismissBtn.backgroundColor = [UIColor clearColor];
        dismissBtn.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        [dismissBtn addTarget:dismissTarget action:dismissSel forControlEvents:UIControlEventTouchUpInside];
        [ve.contentView addSubview:dismissBtn];
    }

    [rootView insertSubview:ve atIndex:0];
    return [ve autorelease];
}

static inline void SFPMaterialAddHeaderWash(UIView *card, CGFloat width, CGFloat height) {
    if (!card) return;
    UIView *banner = [[UIView alloc] initWithFrame:CGRectMake(0.0f, 0.0f, width, height)];
    banner.backgroundColor = [UIColor clearColor];
    banner.clipsToBounds = YES;
    banner.userInteractionEnabled = NO;
    banner.autoresizingMask = UIViewAutoresizingFlexibleWidth;

    CAGradientLayer *grad = [CAGradientLayer layer];
    grad.frame = banner.bounds;
    grad.colors = [NSArray arrayWithObjects:
        (id)SFPColorFromHex(SFP_M3_PRIMARY_TONAL_HEX, 0.65f).CGColor,
        (id)SFPColorFromHex(SFP_M3_SURFACE_HEX, 0.0f).CGColor,
        nil];
    grad.startPoint = CGPointMake(0.0f, 0.0f);
    grad.endPoint = CGPointMake(1.0f, 1.0f);
    [banner.layer insertSublayer:grad atIndex:0];

    UIView *hairline = [[UIView alloc] initWithFrame:CGRectMake(0.0f, height - 1.0f, width, 1.0f)];
    hairline.backgroundColor = [UIColor colorWithWhite:1.0f alpha:0.08f];
    hairline.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleTopMargin;
    [banner addSubview:hairline];
    [hairline release];

    [card insertSubview:banner atIndex:0];
    [banner release];
}

static inline UILabel *SFPMaterialMakeEyebrow(NSString *text, CGRect frame, uint32_t hexColor) {
    UILabel *lbl = [[UILabel alloc] initWithFrame:frame];
    lbl.backgroundColor = [UIColor clearColor];
    lbl.textColor = SFPColorFromHex(hexColor, 1.0f);
    lbl.font = [UIFont boldSystemFontOfSize:10.5f];
    lbl.text = text;
    return [lbl autorelease];
}

static inline void SFPMaterialStyleTextField(UITextField *tf, NSString *placeholder, BOOL focused) {
    if (!tf) return;
    tf.backgroundColor = SFPColorFromHex(SFP_M3_CONTAINER_HIGH_HEX, 1.0f);
    tf.textColor = SFPColorFromHex(SFP_M3_ON_SURFACE_HEX, 1.0f);
    tf.tintColor = SFPColorFromHex(SFP_M3_PRIMARY_HEX, 1.0f);
    tf.font = [UIFont systemFontOfSize:14.0f];
    tf.borderStyle = UITextBorderStyleNone;
    tf.layer.cornerRadius = SFP_M3_RADIUS_INPUT;
    tf.layer.borderWidth = focused ? 1.5f : 1.0f;
    tf.layer.borderColor = focused
        ? SFPColorFromHex(SFP_M3_PRIMARY_HEX, 0.90f).CGColor
        : [UIColor colorWithWhite:1.0f alpha:0.12f].CGColor;
    if (!tf.leftView) {
        UIView *pad = [[UIView alloc] initWithFrame:CGRectMake(0.0f, 0.0f, 12.0f, MAX(24.0f, tf.bounds.size.height))];
        pad.backgroundColor = [UIColor clearColor];
        tf.leftView = pad;
        tf.leftViewMode = UITextFieldViewModeAlways;
        [pad release];
    }
    if (placeholder) {
        NSDictionary *attrs = [NSDictionary dictionaryWithObject:SFPColorFromHex(SFP_M3_ON_SURFACE_MUTED_HEX, 1.0f)
                                                        forKey:NSForegroundColorAttributeName];
        NSAttributedString *as = [[NSAttributedString alloc] initWithString:placeholder attributes:attrs];
        tf.attributedPlaceholder = as;
        [as release];
    }
}

#endif /* SFP_THEME_H */
