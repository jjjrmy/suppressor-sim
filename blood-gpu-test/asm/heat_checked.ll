source_filename = "blood_nvptx"
target datalayout = "e-i64:64-i128:128-v16:16-v32:32-n16:32:64"
target triple = "nvptx64-nvidia-cuda"

%S_6cc74d4dbb9b9260f36229561d3d77b1 = type { i64, i64, i64, i64, i32, i8 }
%S_248d5a6a380bcbebd570bf109b32be90 = type { i64 }
%S_dd379ed40278de5b8fd360f7e597fec2 = type { i64, i64 }
%S_7a2dcc5e2ef8ab0f4b6230eac38b09d0 = type { i64, i64 }
%S_90ec923382abf9d7ff6275f412c42ca6 = type { i64, i8, i8 }
%S_1d69585155d9c7ae4788a927d3864d4c = type { [1 x i64] }
%S_2f52fb823dc94438117ebaa902fb5c04 = type { [4 x i64] }
%S_4ed3c8b4261684335e2b326af8b06f5f = type { i64, i64, i64, i64, i64, [0 x <64 x i8>] }
%S_81035781f46b638c54fdd6770065787b = type { [64 x i64], [0 x <16 x i8>] }
%S_a56a350cb5819bdc26bf65fd48c89bef = type { i64, i64, i64, i64, i64, i64, i64, i64, i64, i64 }
%S_c06678bacd624234fa70fdce17d97ad6 = type { i32 }
%S_253ce0a411ab73c653a9f77f97d4f497 = type { [128 x i64], [0 x <64 x i8>] }
%S_0c3468b336225f9de62bae2bb9533e5f = type { i64 }
%S_dd639469285944674a1bf4b7cde446fa = type { i64 }
%S_6fd571a3688b26a343a0a74b14daba62 = type { [12 x i64] }
%S_9eb514812b6795d203dbb26741963d52 = type { i32, i32, i64, i64, i64, i32, i32, i32, i16, i16 }
%S_2725a5dd77d314b9494037c401fa673b = type { i32, i32 }
%S_c5be99d1ac21b0967960d330a542b452 = type { i64, i64, i64, i64, i64, i64, i8, i8 }
%S_a8ab45527f642c00e908638d7228a3fe = type { [64 x i64] }
%S_d9a031d177486df4d0ffab771ef930fc = type { [4096 x i8] }
%S_3e05db4147c8f5b7ede4e3005c77282e = type { i64 }
%S_6d8e569b81462da2aaac130180349a9f = type { [37 x i64] }
%S_0bb8e9578ec6b6f8d4459102cff5013b = type { [8 x i64] }
%E_e866839c39217537522df758ca3ca4c0 = type { i8, [1 x i64] }
%EV_e866839c39217537522df758ca3ca4c0_0 = type { {} }
%EV_e866839c39217537522df758ca3ca4c0_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_4a93c0f1b7182991d0d18482e2a85079 = type { i8, [1 x i64] }
%EV_4a93c0f1b7182991d0d18482e2a85079_0 = type { i8 }
%EV_4a93c0f1b7182991d0d18482e2a85079_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_0a4d793efd4b784c4ba30615701616ea = type { i8, [1 x i64] }
%EV_0a4d793efd4b784c4ba30615701616ea_0 = type { i64 }
%EV_0a4d793efd4b784c4ba30615701616ea_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_c6b627e87844fe80bc28dfc08847ff43 = type { i8, [1 x i64] }
%EV_c6b627e87844fe80bc28dfc08847ff43_1 = type { %S_248d5a6a380bcbebd570bf109b32be90 }
%E_12881578a29672e6ec7fb46dda7b5ef3 = type { i8, [1 x i64] }
%EV_12881578a29672e6ec7fb46dda7b5ef3_1 = type { i64 }
%E_cd93651080c364ddbced374b2d9e6078 = type { i8, [1 x i64] }
%EV_cd93651080c364ddbced374b2d9e6078_0 = type { i64 }
%EV_cd93651080c364ddbced374b2d9e6078_1 = type { i64 }
%E_e2bf7fa6fa880a9fcb83ac81d6ed0557 = type { i8, [2 x i64] }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_0 = type { i64 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_1 = type { i64, i8 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_3 = type { i64 }
%E_905f21b803d33be644f975c77037307a = type { i8, [1 x i64] }
%EV_905f21b803d33be644f975c77037307a_0 = type { i64 }
declare { i32, i1 } @llvm.uadd.with.overflow.i32(i32, i32) nounwind readnone
declare { i64, i1 } @llvm.umul.with.overflow.i64(i64, i64) nounwind readnone
declare { i64, i1 } @llvm.uadd.with.overflow.i64(i64, i64) nounwind readnone
declare void @llvm.trap() noreturn nounwind
declare i32 @llvm.nvvm.read.ptx.sreg.tid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.tid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.tid.z() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.z() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.z() nounwind memory(none)
define internal fastcc i8 @blood$e19cd27331953dea12a0f2a5128fd584(i64 noundef %arg_0, i64 noundef %arg_1, i32 noundef %arg_2, double noundef %arg_3) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca i32, align 4
  %slot_3 = alloca double, align 8
  %slot_4 = alloca i32, align 4
  %slot_5 = alloca i32, align 4
  %slot_6 = alloca i32, align 4
  %slot_7 = alloca i64, align 8
  %slot_8 = alloca i64, align 8
  %slot_9 = alloca i64, align 8
  %slot_10 = alloca double, align 8
  %slot_11 = alloca double, align 8
  %slot_12 = alloca i8, align 1
  %slot_13 = alloca {}, align 1
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i32 %arg_2, ptr %slot_2, align 4
  store double %arg_3, ptr %slot_3, align 8
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_4, align 4
  %gpu_ctaid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.y(), !range !5
  %gpu_ntid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.y(), !range !3
  %gpu_tid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.tid.y(), !range !4
  %gpu_gid_mul_1 = mul i32 %gpu_ctaid_y_1, %gpu_ntid_y_1
  %r_1 = add i32 %gpu_gid_mul_1, %gpu_tid_y_1
  store i32 %r_1, ptr %slot_5, align 4
  %gpu_ctaid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.z(), !range !5
  %gpu_ntid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.z(), !range !6
  %gpu_tid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.tid.z(), !range !7
  %gpu_gid_mul_2 = mul i32 %gpu_ctaid_z_2, %gpu_ntid_z_2
  %r_2 = add i32 %gpu_gid_mul_2, %gpu_tid_z_2
  store i32 %r_2, ptr %slot_6, align 4
  %r_4 = load i32, ptr %slot_4, align 4
  %r_5 = icmp eq i32 %r_4, 0
  br i1 %r_5, label %bb_3, label %bb_4
bb_1:
  br label %bb_18
bb_2:
  %bz8_3 = zext i1 true to i8
  store i8 %bz8_3, ptr %slot_12, align 1
  br label %bb_15
bb_3:
  br label %bb_2
bb_4:
  %r_7 = load i32, ptr %slot_5, align 4
  %r_8 = icmp eq i32 %r_7, 0
  br i1 %r_8, label %bb_5, label %bb_6
bb_5:
  br label %bb_2
bb_6:
  %r_10 = load i32, ptr %slot_6, align 4
  %r_11 = icmp eq i32 %r_10, 0
  br i1 %r_11, label %bb_7, label %bb_8
bb_7:
  br label %bb_2
bb_8:
  %r_13 = load i32, ptr %slot_4, align 4
  %ovp_4 = call { i32, i1 } @llvm.uadd.with.overflow.i32(i32 %r_13, i32 1)
  %ovb_4 = extractvalue { i32, i1 } %ovp_4, 1
  br i1 %ovb_4, label %ov_trap_4, label %ov_ok_4, !prof !0
ov_trap_4:
  call void @llvm.trap()
  unreachable
ov_ok_4:
  %r_14 = extractvalue { i32, i1 } %ovp_4, 0
  %r_15 = load i32, ptr %slot_2, align 4
  %r_16 = icmp uge i32 %r_14, %r_15
  br i1 %r_16, label %bb_9, label %bb_10
bb_9:
  br label %bb_2
bb_10:
  %r_18 = load i32, ptr %slot_5, align 4
  %ovp_5 = call { i32, i1 } @llvm.uadd.with.overflow.i32(i32 %r_18, i32 1)
  %ovb_5 = extractvalue { i32, i1 } %ovp_5, 1
  br i1 %ovb_5, label %ov_trap_5, label %ov_ok_5, !prof !0
ov_trap_5:
  call void @llvm.trap()
  unreachable
ov_ok_5:
  %r_19 = extractvalue { i32, i1 } %ovp_5, 0
  %r_20 = load i32, ptr %slot_2, align 4
  %r_21 = icmp uge i32 %r_19, %r_20
  br i1 %r_21, label %bb_11, label %bb_12
bb_11:
  br label %bb_2
bb_12:
  %r_23 = load i32, ptr %slot_6, align 4
  %ovp_6 = call { i32, i1 } @llvm.uadd.with.overflow.i32(i32 %r_23, i32 1)
  %ovb_6 = extractvalue { i32, i1 } %ovp_6, 1
  br i1 %ovb_6, label %ov_trap_6, label %ov_ok_6, !prof !0
ov_trap_6:
  call void @llvm.trap()
  unreachable
ov_ok_6:
  %r_24 = extractvalue { i32, i1 } %ovp_6, 0
  %r_25 = load i32, ptr %slot_2, align 4
  %r_26 = icmp uge i32 %r_24, %r_25
  br i1 %r_26, label %bb_13, label %bb_14
bb_13:
  br label %bb_2
bb_14:
  %bz8_7 = zext i1 false to i8
  store i8 %bz8_7, ptr %slot_12, align 1
  br label %bb_15
bb_15:
  %r_29.b8 = load i8, ptr %slot_12, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_29 = trunc i8 %r_29.b8 to i1
  br i1 %r_29, label %bb_16, label %bb_17
bb_16:
  ret i8 0
bb_17:
  br label %bb_1
bb_18:
  %r_33 = load i32, ptr %slot_2, align 4
  %r_34 = zext i32 %r_33 to i64
  store i64 %r_34, ptr %slot_7, align 8
  %r_35 = load i64, ptr %slot_7, align 8
  %r_36 = load i64, ptr %slot_7, align 8
  %r_37 = mul nuw i64 %r_35, %r_36
  store i64 %r_37, ptr %slot_8, align 8
  %r_38 = load i32, ptr %slot_4, align 4
  %r_39 = zext i32 %r_38 to i64
  %r_40 = load i32, ptr %slot_5, align 4
  %r_41 = zext i32 %r_40 to i64
  %r_42 = load i64, ptr %slot_7, align 8
  %r_43 = mul nuw i64 %r_42, %r_41
  %r_44 = add nuw i64 %r_39, %r_43
  %r_45 = load i32, ptr %slot_6, align 4
  %r_46 = zext i32 %r_45 to i64
  %r_47 = load i64, ptr %slot_8, align 8
  %ovp_8 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_47, i64 %r_46)
  %ovb_8 = extractvalue { i64, i1 } %ovp_8, 1
  br i1 %ovb_8, label %ov_trap_8, label %ov_ok_8, !prof !0
ov_trap_8:
  call void @llvm.trap()
  unreachable
ov_ok_8:
  %r_48 = extractvalue { i64, i1 } %ovp_8, 0
  %ovp_9 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_44, i64 %r_48)
  %ovb_9 = extractvalue { i64, i1 } %ovp_9, 1
  br i1 %ovb_9, label %ov_trap_9, label %ov_ok_9, !prof !0
ov_trap_9:
  call void @llvm.trap()
  unreachable
ov_ok_9:
  %r_49 = extractvalue { i64, i1 } %ovp_9, 0
  store i64 %r_49, ptr %slot_9, align 8
  %r_50 = load i64, ptr %slot_0, align 8
  %r_52 = load i64, ptr %slot_9, align 8
  %r_53 = mul i64 %r_52, 8
  %r_54 = add i64 %r_50, %r_53
  %gpu_p_11 = inttoptr i64 %r_54 to ptr addrspace(1)
  %r_55 = load double, ptr addrspace(1) %gpu_p_11, align 8
  store double %r_55, ptr %slot_10, align 8
  %r_56 = load i64, ptr %slot_0, align 8
  %r_58 = load i64, ptr %slot_9, align 8
  %r_59 = sub nuw i64 %r_58, 1
  %r_61 = mul i64 %r_59, 8
  %r_62 = add i64 %r_56, %r_61
  %gpu_p_13 = inttoptr i64 %r_62 to ptr addrspace(1)
  %r_63 = load double, ptr addrspace(1) %gpu_p_13, align 8
  %r_64 = load i64, ptr %slot_0, align 8
  %r_66 = load i64, ptr %slot_9, align 8
  %ovp_15 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_66, i64 1)
  %ovb_15 = extractvalue { i64, i1 } %ovp_15, 1
  br i1 %ovb_15, label %ov_trap_15, label %ov_ok_15, !prof !0
ov_trap_15:
  call void @llvm.trap()
  unreachable
ov_ok_15:
  %r_67 = extractvalue { i64, i1 } %ovp_15, 0
  %r_69 = mul i64 %r_67, 8
  %r_70 = add i64 %r_64, %r_69
  %gpu_p_16 = inttoptr i64 %r_70 to ptr addrspace(1)
  %r_71 = load double, ptr addrspace(1) %gpu_p_16, align 8
  %r_72 = fadd double %r_63, %r_71
  %r_73 = load i64, ptr %slot_0, align 8
  %r_74 = load i64, ptr %slot_9, align 8
  %r_75 = load i64, ptr %slot_7, align 8
  %r_76 = sub nuw i64 %r_74, %r_75
  %r_78 = mul i64 %r_76, 8
  %r_79 = add i64 %r_73, %r_78
  %gpu_p_18 = inttoptr i64 %r_79 to ptr addrspace(1)
  %r_80 = load double, ptr addrspace(1) %gpu_p_18, align 8
  %r_81 = load i64, ptr %slot_0, align 8
  %r_82 = load i64, ptr %slot_9, align 8
  %r_83 = load i64, ptr %slot_7, align 8
  %ovp_20 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_82, i64 %r_83)
  %ovb_20 = extractvalue { i64, i1 } %ovp_20, 1
  br i1 %ovb_20, label %ov_trap_20, label %ov_ok_20, !prof !0
ov_trap_20:
  call void @llvm.trap()
  unreachable
ov_ok_20:
  %r_84 = extractvalue { i64, i1 } %ovp_20, 0
  %r_86 = mul i64 %r_84, 8
  %r_87 = add i64 %r_81, %r_86
  %gpu_p_21 = inttoptr i64 %r_87 to ptr addrspace(1)
  %r_88 = load double, ptr addrspace(1) %gpu_p_21, align 8
  %r_89 = fadd double %r_80, %r_88
  %r_90 = fadd double %r_72, %r_89
  %r_91 = load i64, ptr %slot_0, align 8
  %r_92 = load i64, ptr %slot_9, align 8
  %r_93 = load i64, ptr %slot_8, align 8
  %r_94 = sub nuw i64 %r_92, %r_93
  %r_96 = mul i64 %r_94, 8
  %r_97 = add i64 %r_91, %r_96
  %gpu_p_23 = inttoptr i64 %r_97 to ptr addrspace(1)
  %r_98 = load double, ptr addrspace(1) %gpu_p_23, align 8
  %r_99 = load i64, ptr %slot_0, align 8
  %r_100 = load i64, ptr %slot_9, align 8
  %r_101 = load i64, ptr %slot_8, align 8
  %ovp_25 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_100, i64 %r_101)
  %ovb_25 = extractvalue { i64, i1 } %ovp_25, 1
  br i1 %ovb_25, label %ov_trap_25, label %ov_ok_25, !prof !0
ov_trap_25:
  call void @llvm.trap()
  unreachable
ov_ok_25:
  %r_102 = extractvalue { i64, i1 } %ovp_25, 0
  %r_104 = mul i64 %r_102, 8
  %r_105 = add i64 %r_99, %r_104
  %gpu_p_26 = inttoptr i64 %r_105 to ptr addrspace(1)
  %r_106 = load double, ptr addrspace(1) %gpu_p_26, align 8
  %r_107 = fadd double %r_98, %r_106
  %r_108 = fadd double %r_90, %r_107
  store double %r_108, ptr %slot_11, align 8
  %r_109 = load i64, ptr %slot_1, align 8
  %r_111 = load i64, ptr %slot_9, align 8
  %r_112 = mul i64 %r_111, 8
  %r_113 = add i64 %r_109, %r_112
  %r_114 = bitcast i64 4618441417868443648 to double
  %r_115 = load double, ptr %slot_10, align 8
  %r_116 = fmul double %r_114, %r_115
  %r_117 = load double, ptr %slot_11, align 8
  %r_118 = fsub double %r_117, %r_116
  %r_119 = load double, ptr %slot_3, align 8
  %r_120 = fmul double %r_119, %r_118
  %r_121 = load double, ptr %slot_10, align 8
  %r_122 = fadd double %r_121, %r_120
  %gpu_p_28 = inttoptr i64 %r_113 to ptr addrspace(1)
  store double %r_122, ptr addrspace(1) %gpu_p_28, align 8
  ret i8 0
}
define ptx_kernel void @heat_step(i64 %k_0, i64 %k_1, i32 %k_2, double %k_3) #10 {
entry:
  %_u = call fastcc i8 @blood$e19cd27331953dea12a0f2a5128fd584(i64 %k_0, i64 %k_1, i32 %k_2, double %k_3) convergent
  ret void
}
attributes #0 = { nounwind convergent }
attributes #10 = { nounwind convergent }
!0 = !{!"branch_weights", i32 1, i32 10000}
!1 = !{!"branch_weights", i32 10000, i32 1}
!2 = !{i32 0, i32 2147483647}
!3 = !{i32 1, i32 1025}
!4 = !{i32 0, i32 1024}
!5 = !{i32 0, i32 65535}
!6 = !{i32 1, i32 65}
!7 = !{i32 0, i32 64}
